use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum RegenKind {
    None,
    Linear { rate: f32 },
    Logistic { rate: f32, cap: f32 },
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ResourcePatch {
    pub kind: String,
    pub x: i32,
    pub y: i32,
    pub stock: f32,
    pub regen: RegenKind,
}
