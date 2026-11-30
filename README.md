# agentguard
AgentGuard is a testing and reliability platform for AI agents. It helps teams verify
that an LLM-powered application is accurate, honest, secure and cost-effective before
it reaches production.

- **Evaluate** responses with configurable checks (exact, regex, JSON, similarity, grounding)
- **Detect hallucinations** by checking each claim against the supplied context
- **Probe security** with 14 built-in attacks: prompt injection, jailbreaks, system-prompt
  leaks, indirect injection and data exfiltration
- **Catch regressions** by comparing every run against a marked baseline
- **Compare models** side by side on quality, latency (p50/p95), tokens and estimated cost
- **Gate releases** in CI with a CLI that exits non-zero when quality drops
