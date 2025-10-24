use crate::agents::Drives;

#[derive(Debug, Clone, Default)]
pub struct RewardWeights {
    pub external: f32,
    pub homeostatic: f32,
    pub social: f32,
}

pub fn homeostatic_reward(d: &Drives, set: &Drives, _lambdas: &Drives) -> f32 {
    // Simple Huber-like penalty around set-points.
    fn huber(delta: f32) -> f32 {
        let a = 0.1;
        if delta.abs() <= a {
            0.5 * delta * delta
        } else {
            a * (delta.abs() - 0.5 * a)
        }
    }
    -huber(d.hunger - set.hunger)
        - huber(d.thirst - set.thirst)
        - huber(d.temperature - set.temperature)
        - huber(d.fatigue - set.fatigue)
        - huber(d.social - set.social)
}
