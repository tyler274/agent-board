#![forbid(unsafe_code)]
//! Additive, idempotent edits for the JSON, TOML, YAML, and Markdown files a
//! harness registration owns. A patch never removes a key it did not write.

use std::path::Path;

use super::{has_marker, server_entry, toml_table, yaml_block, Kind, Registration};

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Plan {
    /// File missing, or present but lacking the registration.
    Write { path_display: String, next: String },
    /// Registration already matches.
    Unchanged,
    /// File exists and is not valid for its kind, so it is left untouched.
    Invalid {
        path_display: String,
        reason: String,
    },
}

pub fn plan(reg: &Registration, current: Option<&str>, board_db: &Path) -> Plan {
    let display = reg.path.display().to_string();
    match &reg.kind {
        Kind::Json { table } => plan_json(&display, table, current, board_db),
        Kind::Toml => plan_toml(&display, current, board_db),
        Kind::Yaml => plan_yaml(&display, current, board_db),
        Kind::Markdown { body } => plan_markdown(current, body),
    }
}

fn plan_json(display: &str, table: &str, current: Option<&str>, board_db: &Path) -> Plan {
    let entry = server_entry(table, board_db);
    let (key, value) = entry
        .as_object()
        .and_then(|o| o.iter().next())
        .expect("server entry has one key");
    let Some(text) = current else {
        let mut root = serde_json::Map::new();
        let mut section = serde_json::Map::new();
        section.insert(key.clone(), value.clone());
        root.insert(table.to_owned(), serde_json::Value::Object(section));
        return Plan::Write {
            path_display: display.to_owned(),
            next: format_json(&serde_json::Value::Object(root)),
        };
    };
    let Ok(mut root) = serde_json::from_str::<serde_json::Value>(text) else {
        return Plan::Invalid {
            path_display: display.to_owned(),
            reason: "existing file is not valid JSON".into(),
        };
    };
    let Some(object) = root.as_object_mut() else {
        return Plan::Invalid {
            path_display: display.to_owned(),
            reason: "existing JSON is not an object".into(),
        };
    };
    let section = object
        .entry(table)
        .or_insert_with(|| serde_json::Value::Object(serde_json::Map::new()));
    let Some(section) = section.as_object_mut() else {
        return Plan::Invalid {
            path_display: display.to_owned(),
            reason: format!("existing `{table}` value is not an object"),
        };
    };
    if section.get(key) == Some(value) {
        return Plan::Unchanged;
    }
    if let Some(existing) = section.get(key) {
        let legacy = match table {
            "mcp" => {
                serde_json::json!({"type":"local", "command":["agent-board", "mcp"], "enabled":true})
            }
            "servers" => {
                serde_json::json!({"type":"stdio", "command":"agent-board", "args":["mcp"]})
            }
            _ => serde_json::json!({"command":"agent-board", "args":["mcp"]}),
        };
        if existing != &legacy {
            return Plan::Invalid {
                path_display: display.to_owned(),
                reason: format!("existing `{key}` entry differs; left untouched"),
            };
        }
    }
    section.insert(key.clone(), value.clone());
    Plan::Write {
        path_display: display.to_owned(),
        next: format_json(&root),
    }
}

fn format_json(value: &serde_json::Value) -> String {
    let mut text = serde_json::to_string_pretty(value).unwrap_or_else(|_| "{}".into());
    text.push('\n');
    text
}

fn plan_toml(display: &str, current: Option<&str>, board_db: &Path) -> Plan {
    let table = toml_table(board_db);
    let Some(text) = current else {
        return Plan::Write {
            path_display: display.to_owned(),
            next: table,
        };
    };
    if text.contains(&table) {
        return Plan::Unchanged;
    }
    if !toml_well_formed(text) {
        return Plan::Invalid {
            path_display: display.to_owned(),
            reason: "existing file is not valid TOML".into(),
        };
    }
    if text.contains("agent_board") {
        const LEGACY: &str =
            "[mcp_servers.agent_board]\ncommand = \"agent-board\"\nargs = [\"mcp\"]\n";
        if text.matches("agent_board").count() == 1
            && text.split_once(LEGACY).is_some_and(|(before, after)| {
                (before.is_empty() || before.ends_with('\n'))
                    && (after.trim().is_empty() || after.trim_start().starts_with('['))
            })
        {
            return Plan::Write {
                path_display: display.to_owned(),
                next: text.replacen(LEGACY, &table, 1),
            };
        }
        return Plan::Invalid {
            path_display: display.to_owned(),
            reason: "existing mcp_servers.agent_board table differs; left untouched".into(),
        };
    }
    let mut next = text.to_owned();
    if !next.ends_with('\n') {
        next.push('\n');
    }
    next.push('\n');
    next.push_str(&table);
    Plan::Write {
        path_display: display.to_owned(),
        next,
    }
}

/// Enough of a TOML check to refuse a clearly broken file: balanced quotes,
/// no bare tab inside a quoted string, and tables on their own line.
fn toml_well_formed(text: &str) -> bool {
    for line in text.lines() {
        let mut quotes = 0u32;
        let mut escaped = false;
        for ch in line.chars() {
            if escaped {
                escaped = false;
                continue;
            }
            match ch {
                '\\' if quotes % 2 == 1 => escaped = true,
                '"' => quotes += 1,
                _ => {}
            }
        }
        if !quotes.is_multiple_of(2) {
            return false;
        }
    }
    true
}

fn plan_yaml(display: &str, current: Option<&str>, board_db: &Path) -> Plan {
    let block = yaml_block(board_db);
    let Some(text) = current else {
        return Plan::Write {
            path_display: display.to_owned(),
            next: block,
        };
    };
    const HEADER: &str = "mcp_servers:\n";
    const LEGACY: &str =
        "  - name: agent_board\n    command: agent-board\n    args:\n      - mcp\n";
    let item = block.strip_prefix(HEADER).expect("generated YAML header");
    if let Some((_, servers)) = text
        .split_once(HEADER)
        .filter(|(before, _)| before.is_empty() || before.ends_with('\n'))
    {
        let list: String = servers
            .split_inclusive('\n')
            .take_while(|line| line.starts_with([' ', '#']) || line.trim().is_empty())
            .collect();
        if list.starts_with(item) || list.contains(&format!("\n{item}")) {
            return Plan::Unchanged;
        }
        if text.matches("name: agent_board").count() == 1
            && yaml_well_formed(text)
            && list.split_once(LEGACY).is_some_and(|(prefix, rest)| {
                (prefix.is_empty() || prefix.ends_with('\n'))
                    && rest
                        .lines()
                        .find(|line| !line.trim().is_empty() && !line.trim_start().starts_with('#'))
                        .is_none_or(|line| line.starts_with("  - "))
            })
        {
            return Plan::Write {
                path_display: display.to_owned(),
                next: text.replacen(LEGACY, item, 1),
            };
        }
    }
    if !yaml_well_formed(text) {
        return Plan::Invalid {
            path_display: display.to_owned(),
            reason: "existing file is not valid YAML".into(),
        };
    }
    if text.lines().any(|line| line.starts_with("mcp_servers:")) {
        return Plan::Invalid {
            path_display: display.to_owned(),
            reason: "existing mcp_servers list differs; left untouched".into(),
        };
    }
    let mut next = text.to_owned();
    if !next.ends_with('\n') {
        next.push('\n');
    }
    next.push_str(&block);
    Plan::Write {
        path_display: display.to_owned(),
        next,
    }
}

fn yaml_well_formed(text: &str) -> bool {
    text.lines().all(|line| {
        let trimmed = line.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') {
            return true;
        }
        !trimmed.starts_with('{') && !trimmed.contains('\t')
    })
}

fn plan_markdown(current: Option<&str>, body: &str) -> Plan {
    match current {
        Some(text) if has_marker(text) => Plan::Unchanged,
        Some(text) => {
            let mut next = text.to_owned();
            if !next.ends_with('\n') {
                next.push('\n');
            }
            next.push('\n');
            next.push_str(body);
            Plan::Write {
                path_display: String::new(),
                next,
            }
        }
        None => Plan::Write {
            path_display: String::new(),
            next: body.to_owned(),
        },
    }
}
