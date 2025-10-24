use axum::{
    extract::{ConnectInfo, Query, State},
    http::{HeaderMap, StatusCode},
    response::{
        sse::{Event as SseEvent, KeepAlive},
        Json, Sse,
    },
    routing::{get, post},
    serve, Router,
};
use engine::{actions::Action, agents::Agent, resources::ResourcePatch, Event, World, WorldConfig};
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::{
    collections::{HashMap, HashSet},
    convert::Infallible,
    net::SocketAddr,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};
use tokio::{net::TcpListener, sync::mpsc};
use tokio_stream::wrappers::ReceiverStream;
use tracing::warn;
use uuid::Uuid;

const LOG_LIMIT_DEFAULT: usize = 128;
const LOG_LIMIT_MAX: usize = 512;
const LOG_RATE_LIMIT_MAX: usize = 30;
const LOG_RATE_LIMIT_WINDOW: Duration = Duration::from_secs(60);
const SSE_POLL_INTERVAL: Duration = Duration::from_millis(500);
const SSE_KEEPALIVE_INTERVAL: Duration = Duration::from_secs(5);
const OBSERVE_BATCH_MAX: usize = 32;
const NEARBY_RADIUS: i32 = 5;

type SseStream = ReceiverStream<Result<SseEvent, Infallible>>;

#[derive(Clone)]
struct AppState {
    world: Arc<Mutex<World>>,
    rate_limiter: Arc<Mutex<RateLimiter>>,
}

#[derive(Debug)]
struct RateLimiter {
    max: usize,
    window: Duration,
    buckets: HashMap<String, Vec<Instant>>,
}

impl RateLimiter {
    fn new(max: usize, window: Duration) -> Self {
        Self {
            max,
            window,
            buckets: HashMap::new(),
        }
    }

    fn check(&mut self, key: &str) -> bool {
        let now = Instant::now();
        let bucket = self.buckets.entry(key.to_string()).or_default();
        bucket.retain(|instant| now.duration_since(*instant) < self.window);
        if bucket.len() >= self.max {
            false
        } else {
            bucket.push(now);
            true
        }
    }
}

#[derive(Serialize)]
struct Health {
    ok: bool,
}

#[derive(Serialize)]
struct ResetResponse {
    ok: bool,
    seed: u64,
}

#[derive(Deserialize)]
struct ObserveQuery {
    agent_id: Option<Uuid>,
}

#[derive(Deserialize)]
struct ActionRequest {
    agent_id: Uuid,
    action: Action,
}

#[derive(Debug, Deserialize)]
struct LogQuery {
    after: Option<String>,
    limit: Option<usize>,
    kind: Option<String>,
}

#[derive(Serialize)]
struct LogProof {
    seed: String,
    tail_hash: String,
}

#[derive(Serialize)]
struct LogResponse {
    events: Vec<Event>,
    #[serde(skip_serializing_if = "Option::is_none")]
    next: Option<String>,
    proof: LogProof,
}

#[derive(Deserialize)]
struct SpawnRequest {
    name: Option<String>,
}

#[derive(Serialize)]
struct SpawnResponse {
    agent_id: Uuid,
}

#[derive(Deserialize)]
struct ObserveBatchRequest {
    agent_ids: Vec<Uuid>,
    #[serde(default)]
    include_world: bool,
}

#[derive(Serialize)]
struct ObservationEntry {
    ok: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    observation: Option<serde_json::Value>,
    #[serde(skip_serializing_if = "Option::is_none")]
    error: Option<ObserveBatchError>,
}

#[derive(Serialize)]
struct ObserveBatchError {
    code: String,
    message: String,
}

#[derive(Serialize)]
struct ObserveBatchResponse {
    tick: u64,
    max_batch: usize,
    observations: HashMap<Uuid, ObservationEntry>,
    #[serde(skip_serializing_if = "Option::is_none")]
    world_delta: Option<serde_json::Value>,
}

#[derive(Serialize)]
struct ErrorBody {
    error: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    message: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    max: Option<usize>,
}

fn build_router(state: AppState) -> Router {
    Router::new()
        .route("/health", get(health))
        .route("/reset", post(reset))
        .route("/observe", get(observe))
        .route("/observe_batch", post(observe_batch))
        .route("/act", post(act))
        .route("/tick", post(tick))
        .route("/spawn", post(spawn_agent))
        .route("/log", get(log_endpoint))
        .route("/log/stream", get(log_stream))
        .with_state(state)
}

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt::init();

    let world = World::new(WorldConfig::default());
    let state = AppState {
        world: Arc::new(Mutex::new(world)),
        rate_limiter: Arc::new(Mutex::new(RateLimiter::new(
            LOG_RATE_LIMIT_MAX,
            LOG_RATE_LIMIT_WINDOW,
        ))),
    };

    let app = build_router(state);

    let addr = SocketAddr::from(([0, 0, 0, 0], 8080));
    tracing::info!("listening on {}", addr);
    let listener = TcpListener::bind(addr).await.unwrap();
    serve(
        listener,
        app.into_make_service_with_connect_info::<SocketAddr>(),
    )
    .await
    .unwrap();
}

async fn health() -> Json<Health> {
    Json(Health { ok: true })
}

async fn reset(State(state): State<AppState>) -> Json<ResetResponse> {
    let mut w = state.world.lock().unwrap();
    let seed = WorldConfig::default().seed;
    w.reset(WorldConfig::default());
    Json(ResetResponse { ok: true, seed })
}

async fn observe(
    State(state): State<AppState>,
    Query(query): Query<ObserveQuery>,
) -> Json<serde_json::Value> {
    let w = state.world.lock().unwrap();
    let agent = query
        .agent_id
        .and_then(|id| w.agents.iter().find(|a| a.id == id))
        .unwrap_or(&w.agents[0]);
    Json(build_observation(&w, agent))
}

async fn observe_batch(
    State(state): State<AppState>,
    Json(req): Json<ObserveBatchRequest>,
) -> Result<Json<ObserveBatchResponse>, (StatusCode, Json<ErrorBody>)> {
    if req.agent_ids.is_empty() {
        return Err(bad_request(
            "MISSING_AGENT_IDS",
            Some("agent_ids must be non-empty".into()),
        ));
    }
    let mut seen = HashSet::new();
    for id in &req.agent_ids {
        if !seen.insert(*id) {
            return Err(bad_request(
                "DUPLICATE_AGENT_ID",
                Some(format!("agent {id} appears multiple times")),
            ));
        }
    }
    if req.agent_ids.len() > OBSERVE_BATCH_MAX {
        return Err(payload_too_large(OBSERVE_BATCH_MAX));
    }

    let (tick, observations, world_delta) = {
        let w = state.world.lock().unwrap();
        let mut map = HashMap::new();
        for id in &req.agent_ids {
            match w.agents.iter().find(|a| &a.id == id) {
                Some(agent) => {
                    map.insert(*id, ObservationEntry::success(build_observation(&w, agent)));
                }
                None => {
                    map.insert(
                        *id,
                        ObservationEntry::error(
                            "AGENT_NOT_FOUND",
                            format!("agent {id} not registered"),
                        ),
                    );
                }
            }
        }
        let world_delta = if req.include_world {
            Some(build_world_delta(&w))
        } else {
            None
        };
        (w.tick, map, world_delta)
    };

    Ok(Json(ObserveBatchResponse {
        tick,
        max_batch: OBSERVE_BATCH_MAX,
        observations,
        world_delta,
    }))
}

async fn act(
    State(state): State<AppState>,
    Json(req): Json<ActionRequest>,
) -> Json<serde_json::Value> {
    let mut w = state.world.lock().unwrap();
    let res = w.apply(req.agent_id, req.action);
    Json(serde_json::json!({ "ok": res.is_ok() }))
}

async fn tick(State(state): State<AppState>) -> Json<serde_json::Value> {
    let mut w = state.world.lock().unwrap();
    w.step();
    Json(serde_json::json!({ "tick": w.tick }))
}

async fn spawn_agent(
    State(state): State<AppState>,
    Json(req): Json<SpawnRequest>,
) -> Json<SpawnResponse> {
    let mut w = state.world.lock().unwrap();
    let id = w.spawn_agent(req.name);
    Json(SpawnResponse { agent_id: id })
}

async fn log_endpoint(
    State(state): State<AppState>,
    Query(query): Query<LogQuery>,
    ConnectInfo(addr): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
) -> Result<Json<LogResponse>, StatusCode> {
    enforce_rate_limit(&state, &headers, &addr)?;

    let limit = query
        .limit
        .unwrap_or(LOG_LIMIT_DEFAULT)
        .clamp(1, LOG_LIMIT_MAX);
    let kinds = parse_kind_filter(query.kind.as_deref());
    let (slice, seed_hex) = {
        let w = state.world.lock().unwrap();
        let page = w.event_slice(query.after.as_deref(), limit, kinds.as_ref());
        let seed_hex = format!("{:016x}", w.log_seed());
        (page, seed_hex)
    };

    let response = LogResponse {
        events: slice.events,
        next: slice.next,
        proof: LogProof {
            seed: seed_hex,
            tail_hash: slice.tail_hash,
        },
    };

    Ok(Json(response))
}

async fn log_stream(
    State(state): State<AppState>,
    Query(query): Query<LogQuery>,
    ConnectInfo(addr): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
) -> Result<Sse<SseStream>, StatusCode> {
    enforce_rate_limit(&state, &headers, &addr)?;

    let kinds = parse_kind_filter(query.kind.as_deref());
    let after = query.after.clone();
    let world = Arc::clone(&state.world);
    let kinds_clone = kinds.clone();
    let (tx, rx) = mpsc::channel::<Result<SseEvent, Infallible>>(64);

    tokio::spawn(async move {
        let mut cursor = after;
        let mut interval = tokio::time::interval(SSE_POLL_INTERVAL);
        let mut last_heartbeat = Instant::now();

        loop {
            let events = {
                let w = world.lock().unwrap();
                let slice = w.event_slice(cursor.as_deref(), LOG_LIMIT_MAX, kinds_clone.as_ref());
                slice.events
            };

            if !events.is_empty() {
                for event in events {
                    cursor = Some(event.hash.clone());
                    let event_json = match serde_json::to_string(&event) {
                        Ok(json) => json,
                        Err(err) => {
                            warn!("failed to serialize event for SSE: {}", err);
                            continue;
                        }
                    };

                    if tx
                        .send(Ok(SseEvent::default()
                            .id(event.hash.clone())
                            .event("log")
                            .data(event_json)))
                        .await
                        .is_err()
                    {
                        return;
                    }
                }
                continue;
            }

            if last_heartbeat.elapsed() >= SSE_KEEPALIVE_INTERVAL {
                if tx
                    .send(Ok(SseEvent::default().event("keepalive").data("ping")))
                    .await
                    .is_err()
                {
                    return;
                }
                last_heartbeat = Instant::now();
            }

            interval.tick().await;
        }
    });

    let stream = ReceiverStream::new(rx);
    let sse = Sse::new(stream).keep_alive(
        KeepAlive::new()
            .interval(SSE_KEEPALIVE_INTERVAL)
            .text("ping"),
    );
    Ok(sse)
}

fn enforce_rate_limit(
    state: &AppState,
    headers: &HeaderMap,
    addr: &SocketAddr,
) -> Result<(), StatusCode> {
    let key = rate_limit_key(headers, addr);
    let mut limiter = state.rate_limiter.lock().unwrap();
    if limiter.check(&key) {
        Ok(())
    } else {
        Err(StatusCode::TOO_MANY_REQUESTS)
    }
}

fn rate_limit_key(headers: &HeaderMap, addr: &SocketAddr) -> String {
    headers
        .get("x-api-key")
        .and_then(|value| value.to_str().ok())
        .map(|key| format!("key:{key}"))
        .unwrap_or_else(|| format!("ip:{addr}"))
}

fn parse_kind_filter(kind: Option<&str>) -> Option<HashSet<String>> {
    kind.map(|kinds| {
        kinds
            .split(',')
            .filter_map(|k| {
                let trimmed = k.trim();
                if trimmed.is_empty() {
                    None
                } else {
                    Some(trimmed.to_string())
                }
            })
            .collect::<HashSet<String>>()
    })
}

impl ObservationEntry {
    fn success(observation: serde_json::Value) -> Self {
        Self {
            ok: true,
            observation: Some(observation),
            error: None,
        }
    }

    fn error(code: &str, message: String) -> Self {
        Self {
            ok: false,
            observation: None,
            error: Some(ObserveBatchError {
                code: code.to_string(),
                message,
            }),
        }
    }
}

fn build_observation(world: &World, agent: &Agent) -> serde_json::Value {
    json!({
        "agent_id": agent.id,
        "tick": world.tick,
        "position": { "x": agent.x, "y": agent.y, "z": agent.z },
        "inventory": agent.inventory,
        "drives": {
            "hunger": agent.drives.hunger,
            "thirst": agent.drives.thirst,
            "temperature": agent.drives.temperature,
            "fatigue": agent.drives.fatigue,
            "social": agent.drives.social
        },
        "life_stage": agent.life_stage,
        "nearby_agents": gather_nearby_agents(world, agent),
        "market_quotes": build_market_quotes(&world.resources),
    })
}

fn build_world_delta(world: &World) -> serde_json::Value {
    json!({
        "tick": world.tick,
        "dimensions": { "width": world.width, "height": world.height },
        "resources": world.resources,
    })
}

fn gather_nearby_agents(world: &World, agent: &Agent) -> Vec<serde_json::Value> {
    world
        .agents
        .iter()
        .filter(|other| other.id != agent.id)
        .filter_map(|other| {
            let dx = other.x - agent.x;
            let dy = other.y - agent.y;
            let dz = other.z - agent.z;
            let distance = dx.abs() + dy.abs() + dz.abs();
            if distance <= NEARBY_RADIUS {
                Some(json!({
                    "agent_id": other.id,
                    "name": other.name,
                    "life_stage": other.life_stage,
                    "position": { "x": other.x, "y": other.y, "z": other.z },
                    "distance": distance,
                    "drives": {
                        "hunger": other.drives.hunger,
                        "thirst": other.drives.thirst,
                        "temperature": other.drives.temperature,
                        "fatigue": other.drives.fatigue,
                        "social": other.drives.social
                    }
                }))
            } else {
                None
            }
        })
        .collect()
}

fn build_market_quotes(resources: &[ResourcePatch]) -> Vec<serde_json::Value> {
    resources
        .iter()
        .map(|patch| {
            let stock = patch.stock.max(0.0);
            let price = if stock <= 0.0 {
                10.0
            } else {
                (1.0 / stock).min(10.0)
            };
            json!({
                "resource": patch.kind,
                "stock": stock,
                "estimated_price": (price * 100.0).round() / 100.0,
                "location": { "x": patch.x, "y": patch.y }
            })
        })
        .collect()
}

fn bad_request(code: &str, message: Option<String>) -> (StatusCode, Json<ErrorBody>) {
    (
        StatusCode::BAD_REQUEST,
        Json(ErrorBody {
            error: code.to_string(),
            message,
            max: None,
        }),
    )
}

fn payload_too_large(max: usize) -> (StatusCode, Json<ErrorBody>) {
    (
        StatusCode::PAYLOAD_TOO_LARGE,
        Json(ErrorBody {
            error: "BATCH_LIMIT_EXCEEDED".to_string(),
            message: Some("agent_ids exceeds server limit".into()),
            max: Some(max),
        }),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{to_bytes, Body};
    use axum::extract::connect_info::ConnectInfo;
    use axum::http::Request;
    use engine::actions::{Action, Direction};
    use serde_json::{json, Value};
    use tower::ServiceExt;
    use uuid::Uuid;

    fn test_state() -> AppState {
        AppState {
            world: Arc::new(Mutex::new(World::new(WorldConfig::default()))),
            rate_limiter: Arc::new(Mutex::new(RateLimiter::new(
                LOG_RATE_LIMIT_MAX,
                LOG_RATE_LIMIT_WINDOW,
            ))),
        }
    }

    fn with_sample_events(state: &AppState) {
        let mut world = state.world.lock().unwrap();
        let agent_id = world.agents[0].id;
        world
            .apply(
                agent_id,
                Action::MOVE {
                    dir: Direction::E,
                    steps: 2,
                },
            )
            .unwrap();
        world.step();
    }

    async fn get_log_json(app: &Router, uri: &str) -> Value {
        let router = app.clone();
        let mut request = Request::builder()
            .uri(uri)
            .header("x-api-key", "test-suite")
            .body(Body::empty())
            .unwrap();
        request
            .extensions_mut()
            .insert(ConnectInfo(SocketAddr::from(([127, 0, 0, 1], 4000))));

        let response = router.oneshot(request).await.unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let body = to_bytes(response.into_body(), usize::MAX).await.unwrap();
        serde_json::from_slice(&body).unwrap()
    }

    async fn post_json(app: &Router, uri: &str, body: Value) -> (StatusCode, Value) {
        let router = app.clone();
        let mut request = Request::builder()
            .method("POST")
            .uri(uri)
            .header("content-type", "application/json")
            .body(Body::from(body.to_string()))
            .unwrap();
        request
            .extensions_mut()
            .insert(ConnectInfo(SocketAddr::from(([127, 0, 0, 1], 4000))));

        let response = router.oneshot(request).await.unwrap();
        let status = response.status();
        let body = to_bytes(response.into_body(), usize::MAX).await.unwrap();
        let value = serde_json::from_slice(&body).unwrap_or(Value::Null);
        (status, value)
    }

    #[tokio::test]
    async fn log_endpoint_returns_events_and_proof() {
        let state = test_state();
        with_sample_events(&state);
        let app = build_router(state);

        let json = get_log_json(&app, "/log").await;
        let events = json["events"].as_array().unwrap();
        assert!(!events.is_empty());
        assert!(json["proof"]["tail_hash"].as_str().is_some());
        assert!(json["proof"]["seed"].as_str().is_some());
    }

    #[tokio::test]
    async fn log_endpoint_supports_pagination() {
        let state = test_state();
        with_sample_events(&state);
        let app = build_router(state);

        let page_one = get_log_json(&app, "/log?limit=1").await;
        let events_one = page_one["events"].as_array().unwrap();
        assert_eq!(events_one.len(), 1);
        let next = page_one["next"].as_str().unwrap();

        let uri = format!("/log?after={next}&limit=10");
        let page_two = get_log_json(&app, &uri).await;
        let events_two = page_two["events"].as_array().unwrap();
        assert!(!events_two.is_empty());
    }

    #[tokio::test]
    async fn observe_batch_returns_observations() {
        let state = test_state();
        let agent_ids: Vec<Uuid> = {
            let mut world = state.world.lock().unwrap();
            world.spawn_agent(Some("buddy".into()));
            world.agents.iter().map(|a| a.id).collect()
        };
        let app = build_router(state);

        let body = json!({
            "agent_ids": agent_ids,
            "include_world": true
        });
        let (status, json) = post_json(&app, "/observe_batch", body).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(json["tick"].as_u64(), Some(0));
        for id in agent_ids {
            let entry = &json["observations"][id.to_string()];
            assert!(entry["ok"].as_bool().unwrap());
            assert!(entry["observation"]["nearby_agents"].is_array());
            assert!(entry["observation"]["market_quotes"].is_array());
        }
        assert!(json["world_delta"].is_object());
    }

    #[tokio::test]
    async fn observe_batch_handles_missing_agents() {
        let state = test_state();
        let app = build_router(state);
        let missing = Uuid::new_v4();

        let body = json!({ "agent_ids": [missing] });
        let (status, json) = post_json(&app, "/observe_batch", body).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(
            json["observations"][missing.to_string()]["error"]["code"],
            "AGENT_NOT_FOUND"
        );
    }

    #[tokio::test]
    async fn observe_batch_validates_inputs() {
        let state = test_state();
        let app = build_router(state);

        let (status, json) = post_json(&app, "/observe_batch", json!({ "agent_ids": [] })).await;
        assert_eq!(status, StatusCode::BAD_REQUEST);
        assert_eq!(json["error"], "MISSING_AGENT_IDS");

        let ids: Vec<Uuid> = (0..=OBSERVE_BATCH_MAX).map(|_| Uuid::new_v4()).collect();
        let (status, json) = post_json(&app, "/observe_batch", json!({ "agent_ids": ids })).await;
        assert_eq!(status, StatusCode::PAYLOAD_TOO_LARGE);
        assert_eq!(json["error"], "BATCH_LIMIT_EXCEEDED");
    }
}
