use serde::Deserialize;

#[derive(Debug, Clone, Deserialize)]
pub struct WorldConfig {
    pub width: i32,
    pub height: i32,
    pub seed: u64,
    #[serde(default)]
    pub blocked: Vec<BlockConfig>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct BlockConfig {
    pub x: i32,
    pub y: i32,
    #[serde(default)]
    pub z: i32,
}

impl Default for WorldConfig {
    fn default() -> Self {
        Self {
            width: 64,
            height: 64,
            seed: 42,
            blocked: Vec::new(),
        }
    }
}
