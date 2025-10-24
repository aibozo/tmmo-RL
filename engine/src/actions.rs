use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(tag = "type")]
pub enum Action {
    MOVE {
        dir: Direction,
        steps: i32,
    },
    GATHER {
        resource: String,
        qty: i32,
        tool: Option<String>,
    },
    CRAFT {
        item: String,
        qty: i32,
    },
    BUILD {
        building: String,
        x: i32,
        y: i32,
    },
    TRADE {
        give: Vec<(String, i32)>,
        take: Vec<(String, i32)>,
        with: String,
    },
    SPEAK {
        to: String,
        msg: String,
    },
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub enum Direction {
    N,
    S,
    E,
    W,
}

impl Action {
    pub fn kind(&self) -> &'static str {
        match self {
            Action::MOVE { .. } => "MOVE",
            Action::GATHER { .. } => "GATHER",
            Action::CRAFT { .. } => "CRAFT",
            Action::BUILD { .. } => "BUILD",
            Action::TRADE { .. } => "TRADE",
            Action::SPEAK { .. } => "SPEAK",
        }
    }
}
