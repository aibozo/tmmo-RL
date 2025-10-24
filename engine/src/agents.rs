use serde::{Deserialize, Serialize};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum LifeStage {
    Infant,
    Child,
    Adult,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct Drives {
    pub hunger: f32,
    pub thirst: f32,
    pub temperature: f32,
    pub fatigue: f32,
    pub social: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Agent {
    pub id: Uuid,
    pub name: String,
    pub x: i32,
    pub y: i32,
    pub z: i32,
    pub inventory: Vec<(String, i32)>,
    pub drives: Drives,
    pub life_stage: LifeStage,
}
