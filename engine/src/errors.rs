use thiserror::Error;

#[derive(Error, Debug)]
pub enum EngineError {
    #[error("out of bounds")]
    OutOfBounds,
    #[error("insufficient resources")]
    InsufficientResources,
    #[error("invalid action")]
    InvalidAction,
}
