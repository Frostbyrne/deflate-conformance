fn hex(s: &str) -> Vec<u8> { (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i+2],16).unwrap()).collect() }
fn main() {
    for h in ["05ca2101000000009053fe6f2313", "05dc8100000000009015ff95062410"] {
        println!("{h}: {:?}", inflate::inflate_bytes(&hex(h)));
    }
}
