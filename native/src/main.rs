//! Extract session counters from complete JSONL records without retaining prompts or attachments.
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::io::{self, BufRead, BufReader, Read, Write};

#[derive(Deserialize, Serialize)]
struct Record {
    #[serde(rename = "type")]
    kind: Option<String>,
    uuid: Option<String>,
    timestamp: Option<String>,
    ordinal: Option<u64>,
    payload: Option<Payload>,
    message: Option<Message>,
}

#[derive(Deserialize, Serialize)]
struct Payload {
    #[serde(rename = "type")]
    kind: String,
    role: Option<String>,
    info: Option<Value>,
    rate_limits: Option<Value>,
}

#[derive(Deserialize, Serialize)]
struct Message {
    id: Option<String>,
    usage: Option<Value>,
}

impl Record {
    fn relevant(&self) -> bool {
        if let Some(payload) = &self.payload {
            return payload.kind == "token_count"
                || (payload.kind == "message" && payload.role.as_deref() == Some("assistant"));
        }
        self.kind.as_deref() == Some("assistant") && self.message.is_some()
    }
}

// Limit serde to one record even if the record is larger than the input buffer.
struct Line<R> {
    input: R,
    complete: bool,
    bytes: u64,
}

impl<R: BufRead> Read for Line<R> {
    fn read(&mut self, out: &mut [u8]) -> io::Result<usize> {
        if self.complete {
            return Ok(0);
        }
        let data = self.input.fill_buf()?;
        let mut size = out.len().min(data.len());
        if let Some(end) = data[..size].iter().position(|b| *b == 10) {
            size = end + 1;
            self.complete = true;
        }
        out[..size].copy_from_slice(&data[..size]);
        self.input.consume(size);
        self.bytes += size as u64;
        Ok(size)
    }
}

fn main() -> io::Result<()> {
    let mut input = BufReader::with_capacity(65536, io::stdin().lock());
    let mut output = io::BufWriter::new(io::stdout().lock());
    let mut offset = 0u64;
    loop {
        let data = input.fill_buf()?;
        if data.is_empty() {
            break;
        }
        if let Some(end) = data.iter().position(|byte| *byte == 10) {
            if let Ok(record) = serde_json::from_slice::<Record>(&data[..end]) {
                if record.relevant() {
                    writeln!(output, "{}", json!(record))?;
                }
            }
            input.consume(end + 1);
            offset += (end + 1) as u64;
        } else {
            let mut line = Line { input: &mut input, complete: false, bytes: 0 };
            let result = serde_json::from_reader::<_, Record>(&mut line);
            io::copy(&mut line, &mut io::sink())?;
            if !line.complete {
                break;
            }
            let count = line.bytes;
            if let Ok(record) = result {
                if record.relevant() {
                    writeln!(output, "{}", json!(record))?;
                }
            }
            offset += count as u64;
        }
    }
    writeln!(output, "{}", json!({"consumed":offset}))?;
    output.flush()
}
