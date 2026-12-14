//! Ticket 0250's emulator probe for the 3G, after rainbos-4g's research/0048-audio-path probe.
//!
//! audio-probe-3g run --firmware <area> --disk <img> --out <dir> --do <step> ...
//!     Boots rainbow-emu's 3G and drives it. Steps: wait:<ms>, press:<button>, down:<button>, up:<button>,
//!     turn:<steps> (touch wheel steps; one row is six, the first after a pause eight), turnq:<steps> (the same without
//!     waiting), shot:<name>,
//!     peek:<addr>:<words>, trace:<addr>[,<addr>...]:<hits>[:<ms>], watch:<addr>:<hits>:<ms>, record, record-stop:<name>, and
//!     measure:<ms>:<label>, which writes <label>.busy.txt (instructions each core retired, the busy fraction at one
//!     instruction a cycle, the I2S frames played) and <label>.pcs.csv (a PC histogram per core).
//!
//! Addresses below 0x02000000 are osos's, at logical 0, and those from 0x04000000 its uncached window; both read
//! SDRAM at 0x28000000.

use std::collections::HashMap;
use std::fmt::Write as _;
use std::path::PathBuf;

use rainbow_emu::board::{Model, Width};
use rainbow_emu::ctx::Core;
use rainbow_emu::devices::opto::Button;
use rainbow_emu::system::{Config, Stop, System};

fn num(s: &str) -> u64 {
    match s.strip_prefix("0x") {
        Some(h) => u64::from_str_radix(h, 16),
        None => s.replace('_', "").parse(),
    }
    .unwrap_or_else(|_| panic!("not a number: {s}"))
}

fn button(s: &str) -> Button {
    match s {
        "select" => Button::Select,
        "menu" => Button::Menu,
        "play" => Button::Play,
        "next" => Button::Next,
        "previous" => Button::Previous,
        _ => panic!("unknown button {s}"),
    }
}

fn ram(addr: u32) -> u32 {
    match addr {
        0..=0x01ff_ffff => 0x2800_0000 + addr,
        0x0400_0000..=0x05ff_ffff => 0x2800_0000 + (addr - 0x0400_0000),
        _ => addr,
    }
}

struct Probe {
    sys: System,
    out: PathBuf,
}

impl Probe {
    fn run_us(&mut self, us: u64) {
        let end = self.sys.ctx.cycles + us * self.sys.ctx.cycles_per_us;
        if let Err(s) = self.sys.run_to_cycle(end) {
            panic!("stopped: {}", s.describe());
        }
    }

    fn reg(&self, core: Core, r: u8) -> u32 {
        let c = if core == Core::Cpu { &self.sys.cpu } else { &self.sys.cop };
        c.reg_get(c.mode(), r)
    }

    fn measure(&mut self, ms: u64, label: &str) {
        let start_cycles = self.sys.ctx.cycles;
        let start_retired = self.sys.retired;
        let start_frames = self.sys.board.i2s.frames_played;
        let end = start_cycles + ms * 1000 * self.sys.ctx.cycles_per_us;
        let mut hist: [HashMap<u32, u64>; 2] = [HashMap::new(), HashMap::new()];
        while self.sys.ctx.cycles < end {
            for core in [Core::Cpu, Core::Cop] {
                if self.sys.board.cpucon.is_running(core) {
                    let c = if core == Core::Cpu { &self.sys.cpu } else { &self.sys.cop };
                    *hist[core.idx()].entry(c.reg_get(c.mode(), 15)).or_default() += 1;
                }
            }
            if let Err(s) = self.sys.step() {
                if !matches!(s, Stop::Breakpoint { .. } | Stop::Watchpoint { .. }) {
                    panic!("stopped: {}", s.describe());
                }
            }
        }
        let cycles = self.sys.ctx.cycles - start_cycles;
        let frames = self.sys.board.i2s.frames_played - start_frames;
        let mut text = format!(
            "label {label}\nvirtual_ms {}\ncycles {cycles}\ncycles_per_us {}\ni2s_frames {frames}\n",
            cycles / (1000 * self.sys.ctx.cycles_per_us),
            self.sys.ctx.cycles_per_us
        );
        for core in [Core::Cpu, Core::Cop] {
            let n = self.sys.retired[core.idx()] - start_retired[core.idx()];
            let _ = writeln!(
                text,
                "{core:?} instructions {n} busy {:.4} mips {:.2}",
                n as f64 / cycles as f64,
                n as f64 / (cycles as f64 / self.sys.ctx.cycles_per_us as f64)
            );
        }
        print!("{text}");
        std::fs::write(self.out.join(format!("{label}.busy.txt")), &text).unwrap();
        let mut csv = String::from("core,pc,count\n");
        for core in [Core::Cpu, Core::Cop] {
            let mut v: Vec<_> = hist[core.idx()].iter().collect();
            v.sort();
            for (pc, n) in v {
                let _ = writeln!(csv, "{core:?},{pc:#x},{n}");
            }
        }
        std::fs::write(self.out.join(format!("{label}.pcs.csv")), csv).unwrap();
    }

    /// Prints the registers and 16 stack words at the next `n` hits of any of `addrs`, within `ms` of virtual time.
    fn trace(&mut self, addrs: &[u32], n: u64, ms: u64) {
        for &a in addrs {
            self.sys.add_breakpoint(a);
        }
        let end = self.sys.ctx.cycles + ms * 1000 * self.sys.ctx.cycles_per_us;
        let mut hits = 0;
        while hits < n {
            match self.sys.run_to_cycle(end) {
                Ok(()) => break,
                Err(Stop::Breakpoint { core, pc }) => {
                    let r: Vec<String> = (0..16).map(|i| format!("{:08x}", self.reg(core, i))).collect();
                    println!("hit {core:?} pc={pc:08x} r0-r15 {} t={}us", r.join(" "),
                             self.sys.ctx.cycles / self.sys.ctx.cycles_per_us);
                    let sp = self.reg(core, 13);
                    let st: Vec<String> = (0..16)
                        .map(|k| format!("{:08x}", self.sys.board.peek(ram(sp + 4 * k), Width::W32).unwrap_or(0)))
                        .collect();
                    println!("  stack {}", st.join(" "));
                    // The bytes the first stack word points at, such as a resource the lookup found.
                    let at = self.sys.board.peek(ram(sp), Width::W32).unwrap_or(0);
                    let bytes: Vec<String> = (0..32)
                        .map(|k| format!("{:02x}", self.sys.board.peek(ram(at + k), Width::W8).unwrap_or(0)))
                        .collect();
                    println!("  at {at:08x} {}", bytes.join(""));
                    hits += 1;
                    // Step past the breakpoint.
                    self.sys.remove_breakpoint(pc);
                    let _ = self.sys.step();
                    self.sys.add_breakpoint(pc);
                }
                Err(s) => panic!("stopped: {}", s.describe()),
            }
        }
        for &a in addrs {
            self.sys.remove_breakpoint(a);
        }
    }

    /// Prints the writer of the word at `addr`, for the next `n` writes within `ms`.
    fn watch(&mut self, addr: u32, n: u64, ms: u64) {
        use rainbow_emu::board::WatchKind;
        let phys = ram(addr);
        self.sys.add_watchpoint(phys, 4, WatchKind::Write);
        let end = self.sys.ctx.cycles + ms * 1000 * self.sys.ctx.cycles_per_us;
        let mut hits = 0;
        while hits < n {
            match self.sys.run_to_cycle(end) {
                Ok(()) => break,
                Err(Stop::Watchpoint { core, .. }) => {
                    let r: Vec<String> = (0..16).map(|i| format!("{:08x}", self.reg(core, i))).collect();
                    let v = self.sys.board.peek(phys, Width::W32).unwrap_or(0);
                    println!("write {core:?} value {v:08x} r0-r15 {} t={}us", r.join(" "),
                             self.sys.ctx.cycles / self.sys.ctx.cycles_per_us);
                    hits += 1;
                }
                Err(s) => panic!("stopped: {}", s.describe()),
            }
        }
        self.sys.remove_watchpoint(phys, 4, WatchKind::Write);
    }
}

fn run(args: &[String]) {
    let (mut firmware, mut disk_path, mut out, mut steps) = (None, None, None, Vec::new());
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = || it.next().expect("option needs a value").clone();
        match a.as_str() {
            "--firmware" => firmware = Some(val()),
            "--disk" => disk_path = Some(val()),
            "--out" => out = Some(PathBuf::from(val())),
            "--do" => steps.push(val()),
            _ => panic!("unknown option {a}"),
        }
    }
    let out = out.expect("--out");
    std::fs::create_dir_all(&out).unwrap();
    let firmware = std::fs::read(firmware.expect("--firmware")).unwrap();
    let disk = std::fs::read(disk_path.expect("--disk")).unwrap();
    let cfg = Config::for_model(Model::G3);
    let mut sys = System::new(&cfg, &firmware, disk).unwrap();
    sys.ctx.quiet = true;
    let mut p = Probe { sys, out };
    for s in &steps {
        let parts: Vec<&str> = s.split(':').collect();
        println!("-- {s} (step {}, {} ms)", p.sys.steps, p.sys.ctx.cycles / (1000 * p.sys.ctx.cycles_per_us));
        match parts[0] {
            "wait" => p.run_us(num(parts[1]) * 1000),
            "press" => {
                p.sys.board.set_button(button(parts[1]), true);
                p.run_us(100_000);
                p.sys.board.set_button(button(parts[1]), false);
                p.run_us(900_000);
            }
            "down" => p.sys.board.set_button(button(parts[1]), true),
            "up" => p.sys.board.set_button(button(parts[1]), false),
            "turn" => {
                let n: i32 = parts[1].parse().unwrap();
                p.sys.board.turn_wheel(n);
                p.run_us(6_000 * n.unsigned_abs() as u64 + 500_000);
            }
            // Queues touch wheel steps without waiting for them, so that a trace can follow them.
            "turnq" => p.sys.board.turn_wheel(parts[1].parse().unwrap()),
            "record" => p.sys.board.i2s.recording = Some(Vec::new()),
            "record-stop" => {
                std::fs::write(p.out.join(format!("{}.wav", parts[1])), p.sys.board.i2s.recording_wav().unwrap())
                    .unwrap();
                p.sys.board.i2s.recording = None;
            }
            "shot" => {
                let png = rainbow_emu::screenshot_png(&p.sys);
                std::fs::write(p.out.join(format!("{}.png", parts[1])), png).unwrap();
            }
            "peek" => {
                let a = num(parts[1]) as u32;
                let words: Vec<String> = (0..num(parts[2]) as u32)
                    .map(|k| match p.sys.board.peek(ram(a + 4 * k), Width::W32) {
                        Some(v) => format!("{v:08x}"),
                        None => "--------".into(),
                    })
                    .collect();
                println!("{a:#x}: {}", words.join(" "));
            }
            "trace" => p.trace(&parts[1].split(',').map(|a| num(a) as u32).collect::<Vec<_>>(), num(parts[2]), parts.get(3).map(|m| num(m)).unwrap_or(4000)),
            "watch" => p.watch(num(parts[1]) as u32, num(parts[2]), num(parts[3])),
            "measure" => p.measure(num(parts[1]), parts[2]),
            _ => panic!("unknown step {s}"),
        }
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("run") => run(&args[1..]),
        _ => eprintln!("usage: audio-probe-3g run --firmware <area> --disk <img> --out <dir> --do <step> ..."),
    }
}
