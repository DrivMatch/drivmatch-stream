# Stream Now — release handoff (review only)

Baseline: e39854ccc2d56d1424f454037d0fc7f0b11de366.
Production deployment is NOT authorized by this document.

## Evidence
- Catalog materialization: run 48218466630, artifact 16243677947. 5127 input and output signals, 161 candidate groups, zero approved merges.
- General regression: run 48218466516, 42 tests passed.
- Published LAB HLS, injected-error recovery and channel navigation: run 48218097648, artifact 16244606142. YouTube test failed due to CSP blocking dynamic evaluation; corrected in baseline.
- Successor preview run 48218466414: deployment and isolation checks passed at last observation; real playback outcome not yet established.

## Release gates
1. Require completed successful successor preview and inspect real YouTube playback clock and ended event evidence. VOD evidence is not live certification.
2. Require verified live-source playback and expiry handling before claiming YouTube live certification.
3. Keep unreviewed catalog identities separate. Preserve original channel identifiers, URLs, aliases, account favorites and history. A review-only inventory is not a deployable playlist.
4. Require physical Samsung navigation and playback checks.
5. Obtain explicit production approval after evidence review. Before any approved release, record actual production deployment and branch HEAD, preserve existing account data, and prepare rollback to that exact deployment. Never replace live account data with LAB fixtures.
6. MUKA remains unverified; no integration claimed.

## Isolation
LAB uses synthetic session and test media; production uses original account services. Do not direct users to LAB as their normal service. No production merge, deployment, credentials or account data migration in this handoff.
