use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Offer {
    pub item: String,
    pub qty: i32,
    pub price: f32,
    pub seller: String,
}
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Bid {
    pub item: String,
    pub qty: i32,
    pub price: f32,
    pub buyer: String,
}

#[derive(Debug, Default)]
pub struct OrderBook {
    pub offers: Vec<Offer>,
    pub bids: Vec<Bid>,
}

impl OrderBook {
    pub fn clear(&mut self) {
        // TODO[DETAIL]: simple price-time priority clearing
    }
}
