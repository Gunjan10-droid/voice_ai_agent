# Agent flow

```mermaid
flowchart TD
    S([Start]) --> N{Next visit?}
    N -->|yes| C[Calling agent]
    N -->|no| D[Decision agent]
    C -->|confirm or reschedule| T[Detail agent + FAQ search]
    C -->|cancel| N
    C -->|no answer, wrong key, do not call| H[Human handoff]
    T -->|clear| N
    T -->|urgent, unclear, not home, unknown question| H
    H --> N
    D --> E([Schedule and human queue])
```