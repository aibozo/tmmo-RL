#[derive(Debug, Clone, Copy)]
pub struct IsoParams {
    pub tile_w: f32,
    pub tile_h: f32,
    pub elev: f32,
    pub cam_x: f32,
    pub cam_y: f32,
}

pub fn iso_project(x: i32, y: i32, z: i32, p: IsoParams) -> (f32, f32) {
    let xf = x as f32;
    let yf = y as f32;
    let zf = z as f32;
    let u = (xf - yf) * (p.tile_w / 2.0) + p.cam_x;
    let v = (xf + yf) * (p.tile_h / 2.0) - zf * p.elev + p.cam_y;
    (u, v)
}
