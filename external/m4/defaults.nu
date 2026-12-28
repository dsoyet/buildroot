let config = ($env.HOME | path join .config zed)
mkdir $config
let settings = ($config | path join settings.json)
if not ($settings | path exists) {
    {
        disable_ai: false
        auto_update: false
        enable_language_server: false
        telemetry: {metrics: false, diagnostics: false}
        terminal: {shell: {program: "/usr/bin/nu"}}
        agent_servers: {"Codex ACP": {type: custom, command: "/usr/bin/codex-acp", args: [], env: {}}}
    } | to json | save $settings
}
let keys = ($config | path join keymap.json)
if not ($keys | path exists) {
    [{context: Workspace, bindings: {"ctrl-alt-c": ["agent::NewExternalAgentThread" {agent: "Codex ACP"}]}}] | to json | save $keys
}
