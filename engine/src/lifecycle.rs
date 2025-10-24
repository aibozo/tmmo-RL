#[derive(Debug, Clone)]
pub struct TokenBudget {
    pub message_tokens: usize,
    pub compute_quota: usize,
}
