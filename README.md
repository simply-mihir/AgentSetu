<div align="center">
  <h1>AgentSetu</h1>
  <p>
    <b>AI agents that shop and pay, within rules they cannot change.</b>
  </p>
  <p><i>Razorpay payments · MCP · Policy engine · Tamper-evident audit trail</i></p>
  <p>Made for the Razorpay AI Buildathon 2026</p>
  <p>
    <a href="https://agentsetu-mu.vercel.app">
      <img src="https://img.shields.io/badge/Live_demo-Open-2E8B57?style=for-the-badge" alt="Live demo">
    </a>
    <a href="https://github.com/simply-mihir/AgentSetu/actions/workflows/ci.yml">
      <img src="https://img.shields.io/github/actions/workflow/status/simply-mihir/AgentSetu/ci.yml?branch=main&style=for-the-badge&label=CI" alt="CI status">
    </a>
    <a href="https://github.com/simply-mihir/AgentSetu/releases">
      <img src="https://img.shields.io/github/v/release/simply-mihir/AgentSetu?style=for-the-badge" alt="Release">
    </a>
    <a href="LICENSE">
      <img src="https://img.shields.io/badge/License-Proprietary-red?style=for-the-badge" alt="License">
    </a>
  </p>
  <p>
    <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
    <img src="https://img.shields.io/badge/Python-3.12%20to%203.15-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12 to 3.15">
    <img src="https://img.shields.io/badge/Next.js-16-000000?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js 16">
    <img src="https://img.shields.io/badge/React-19-20232A?style=flat-square&logo=react&logoColor=61DAFB" alt="React 19">
    <img src="https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript">
    <img src="https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL">
    <img src="https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white" alt="Redis">
    <img src="https://img.shields.io/badge/MCP-Server-333333?style=flat-square&logo=modelcontextprotocol&logoColor=white" alt="MCP server">
    <img src="https://img.shields.io/badge/SQLModel-SQLAlchemy_2.x-red?style=flat-square" alt="SQLModel">
    <img src="https://img.shields.io/badge/Alembic-Migrations-orange?style=flat-square" alt="Alembic">
    <img src="https://img.shields.io/badge/Razorpay-SDK-02042B?style=flat-square&logo=razorpay&logoColor=white" alt="Razorpay">
    <img src="https://img.shields.io/badge/OpenAI-GPT--4o--mini-412991?style=flat-square&logo=openai&logoColor=white" alt="OpenAI-compatible models">
    <img src="https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker">
    <img src="https://img.shields.io/badge/Pytest-tested-0A9EDC?style=flat-square&logo=pytest&logoColor=white" alt="Pytest">
    <img src="https://img.shields.io/badge/Playwright-Browser_tests-2EAD33?style=flat-square" alt="Playwright">
    <img src="https://img.shields.io/badge/Ruff-Linter-D7FF64?style=flat-square" alt="Ruff">
    <img src="https://img.shields.io/badge/GitHub_Actions-CI%2FCD-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="GitHub Actions">
    <img src="https://img.shields.io/badge/Sentry-Error_Tracking-362D59?style=flat-square&logo=sentry&logoColor=white" alt="Sentry">
    <img src="https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS">
    <img src="https://img.shields.io/badge/Three.js-3D_UI-000000?style=flat-square&logo=threedotjs&logoColor=white" alt="Three.js">
  </p>
</div>

---

**AgentSetu lets AI agents shop and pay without being trusted with money.** An agent finds products and prepares an order. Fixed rules, not the language model, decide whether it may be paid. The payment runs through Razorpay, and every step is recorded in a trail that shows tampering.

It is a complete simulation of agentic commerce, for buyers, stores and agents. It runs with simulated money or with Razorpay test keys.

![The landing page: an order crosses a bridge from the agent to the store and stops at a gate](docs/images/home.png)

**One purchase, start to finish.** The agent finds honey for ₹898. That is above the ₹500 it may spend alone, so the order stops until the buyer approves it. Then the buyer pays.

![Recording: a request is typed, the order waits for approval, the buyer approves and pays](docs/images/purchase.webp)

| At a glance | |
| :--- | :--- |
| **For agents** | MCP server with 17 tools, a manifest per store, and keys with their own limits |
| **For people** | Shop, store console, audit center and settings, on desktop and phone |
| **API** | Over 100 endpoints, 39 tables, SQLite or PostgreSQL |
| **Checked by** | Over 800 backend tests and 34 browser tests on every pull request |

### The problem

Agents can already pick products. Letting them pay raises four questions, and each has an answer here:

| Question | Answer in AgentSetu |
| :--- | :--- |
| What may the agent spend? | Limits per order and per day, blocked stores and categories, and approval by the buyer above a limit |
| What if the model is wrong or manipulated? | It only turns words into a search. `policy/engine.py` decides, and checks again when the payment link is created |
| What if the order changes after approval? | The approval is bound to product, price and quantity by a hash. It works once and expires |
| How can anyone check what happened? | Each event is sealed with a keyed hash that includes the event before it. The receipt says whether the trail is intact |

### Try it online

**<https://agentsetu-mu.vercel.app>**: choose *Try as buyer* or *Try as merchant*. No account and no real money. The free server is awake from 8:00 to 24:00 in India. At night, the first page may take about a minute.

### Run it

With Docker, no keys and no setup:

```bash
git clone https://github.com/simply-mihir/AgentSetu.git && cd AgentSetu && docker compose up --build
```

Open <http://localhost:3000>. If a port is taken: `WEB_PORT=3002 API_PORT=8002 docker compose up --build`. To run it without Docker, see [Quick Start](#9-quick-start--local-development).

To put it online for free, follow [docs/HOSTING.md](docs/HOSTING.md).

### Three-minute tour

1. **Buy.** Choose *Try as buyer* and ask for "organic honey under 500". Select a product, enter any address and pay on the simulated Razorpay page.
2. **Hit a rule.** Lower the automatic limit in Settings and order again. The order now waits for your approval.
3. **Follow the order.** The demo store sends it within two minutes and delivers it soon after. Ask for a refund and it is approved the same way.
4. **Switch sides.** *See the store side* opens a store with a month of orders: send one, decide a refund, look at payouts.
5. **Check the trail.** Open the audit center. Then change a row of `audit_events` in the database and reload: the change is reported.

### Connect your own agent

Create an agent key in Settings, with its own limits, and add the MCP server to any client that supports HTTP. For Claude Code:

```bash
claude mcp add --transport http agentsetu http://localhost:8000/v1/mcp --header "Authorization: Bearer YOUR_AGENT_KEY"
```

Then ask it to buy something. It can search, select, set the address and create the payment link. A person pays.

### What is simulated

| Part | Without keys | With Razorpay test keys |
| :--- | :--- | :--- |
| Payments and refunds | Simulated page | Razorpay's test mode |
| Payouts to stores | Simulated bank | Simulated bank |
| Shipping | The three built-in stores send orders by themselves | Same |
| Understanding requests | Built-in rules, or a model if you set a key | Same |

---

## Table of Contents

1. [Key Features](#1-key-features)
   - 1.1 [Screenshots](#11-screenshots)
2. [System Architecture](#2-system-architecture)
3. [Flow Diagrams](#3-flow-diagrams)
   - 3.1 [User Request Middleware Stack](#31-user-request-middleware-stack)
   - 3.2 [Full Purchase Flow](#32-full-purchase-flow)
   - 3.3 [Transaction State Machine](#33-transaction-state-machine)
   - 3.4 [Policy Engine Decision Tree](#34-policy-engine-decision-tree)
   - 3.5 [Capability Token Lifecycle](#35-capability-token-lifecycle)
   - 3.6 [Razorpay Webhook Flow](#36-razorpay-webhook-flow)
4. [Database Schema](#4-database-schema)
5. [API Reference](#5-api-reference)
6. [Security Architecture](#6-security-architecture)
7. [Analytics & Visibility Scoring](#7-analytics--visibility-scoring)
8. [CI Workflow](#8-ci-workflow)
9. [Quick Start — Local Development](#9-quick-start--local-development)
10. [Running Tests](#10-running-tests)
11. [Project Structure](#11-project-structure)
12. [Environment Configuration](#12-environment-configuration)
13. [Deployment](#13-deployment)
14. [Limitations](#14-limitations)
15. [More Documentation](#15-more-documentation)
16. [License](#16-license)

---

## 1. Key Features

### For buyers

| Feature | Description |
| :--- | :--- |
| **Shop by asking** | "2 packs of turmeric under 500" becomes a budget, a quantity and keywords, then ranked products. |
| **Spending rules** | Automatic limit, approval limit, daily limit, blocked merchants and blocked categories, all editable in Settings. |
| **Approval** | Orders above the automatic limit wait for the buyer. Changing the product, price or quantity cancels the approval. |
| **Basket** | Put products aside and order everything from one store together. Limits, approval, stock and refunds cover the whole order. |
| **Reviews** | Rate a product once it arrived. Search results show the average and what others wrote. |
| **Saved products** | Keep products for later and see if they got cheaper. |
| **Orders** | Search, filter, CSV export, continue an unfinished order, order again, cancel. |
| **Order emails** | Receipts, shipping and refund decisions for buyers, new orders and refund requests for stores. Sent to confirmed addresses only. |
| **Delivery** | One address per order, asked for before paying and reused next time. Buyers see when it was sent and its tracking link. |
| **Two-step sign-in** | Ask for a code from an authenticator app besides the password. Recovery codes help when the phone is lost. |
| **Agent keys** | Give each AI agent its own key with a limit per order and per day. Revoke it at any time. |
| **Receipts and refunds** | A receipt with its audit trail, and one refund request per paid order, for all or part of the amount. |

### For merchants

| Feature | Description |
| :--- | :--- |
| **Catalog** | Import JSON, or add, edit, hide and remove single products. Bad rows are listed; good rows are saved. |
| **Sizes and colours** | Each has its own price and stock. Buyers see one product and pick. |
| **Store controls** | Edit store details, pause and reopen the store, set agent limits and restricted categories. |
| **Delivery fee and discounts** | A fee per order, free from an amount you choose. Codes for a percentage or amount off, with a minimum order, a last day and a number of uses. |
| **GST invoices** | Enter your GSTIN and rates, and every paid order gets a numbered invoice with CGST and SGST, or IGST. Refunds get a credit note. Download each month as CSV. |
| **Reviews** | Read what buyers say about your products and answer. Stores cannot remove reviews; the platform can. |
| **Pictures** | Upload product pictures and a logo from your device, or link to them. Photos are made smaller first. |
| **Stock emails** | Get an email when a product runs low or sells out. Choose the number, or turn it off. |
| **Closing** | Close a store for good once every order, return and payout is settled. Orders and invoices are kept. |
| **Payouts** | Give a bank account and get paid some days after you send an order, less refunds and the platform's fee. |
| **Shipping** | See the address of a paid order, mark it as sent with tracking details, then as delivered. |
| **Team** | Invite people with a single-use link, as a manager or for orders only. The owner changes roles, removes people and can hand the store over. |
| **Refund decisions** | Decide each refund, pay less than the buyer asked for, or let refunds inside the return period, counted from delivery, go through automatically. Unsent items go back into stock. |
| **Dashboard** | Revenue per day, best sellers, net revenue after refunds, and a visibility score with tips. |

### For AI agents

| Feature | Description |
| :--- | :--- |
| **ARM manifest** | Public JSON per merchant: products, prices, stock and policies. |
| **MCP** | 17 tools over JSON-RPC 2.0 at `POST /v1/mcp`, behind the same policy checks as the web app. |
| **Own keys** | A key works only for MCP, reaches only the orders it started, and approves orders only if the buyer allowed it. |

### For the platform

| Feature | Description |
| :--- | :--- |
| **Paying stores** | With test money, stores are paid automatically through a simulated bank. With live keys, make each transfer at your bank and enter its reference. |
| **Fee** | Keep a percentage of each order (2% unless you change it). It is fixed when the buyer pays, and a refund gives its share back. |
| **Admins** | `python make_admin.py you@example.com` in `services/api` makes an account a platform admin. The API cannot. |
| **Lost phones** | `python reset_two_step.py someone@example.com` turns off two-step sign-in for someone who also lost their recovery codes. |

### Engineering

| Capability | Detail |
| :--- | :--- |
| **Deterministic gate** | The LLM never authorizes money. `policy/engine.py` decides, and runs again when the payment link is created. |
| **State machine** | Explicit allowed transitions; illegal ones are rejected. |
| **No double charges** | Row locks, a request fingerprint and `Idempotency-Key` support on payment links. |
| **Late payments** | Links expire after 24 hours. If money still arrives for a closed order, the store is asked to refund it. |
| **Sealed audit trail** | Each event carries an HMAC-SHA256 over its content and the previous seal. Changing, removing or adding one in the database shows on the receipt and in the audit center. Keep a copy of the latest seal to also prove that nothing was cut off the end. |
| **Webhooks** | HMAC-SHA256 verified and deduplicated by provider event ID. |
| **Sessions** | Access tokens (24 h by default) with rotating refresh tokens, both revocable. |
| **RBAC** | `BUYER`, `MERCHANT_OWNER`, `MERCHANT_ADMIN`, `MERCHANT_OPERATOR`, `PLATFORM_ADMIN`. |
| **Demo mode** | Three seeded stores that send orders and approve refunds by themselves, and simulated payments. Visitors try it as a buyer or as a store with a month of invented sales. No API keys needed. |
| **Migrations** | `python migrate.py` brings any database up to date at every start, also with several servers. |
| **Offline tests** | In-memory SQLite and a fake Razorpay. No external services needed. |

### 1.1 Screenshots

| | |
| :---: | :---: |
| ![Ranked products for a request](docs/images/buyer.png) | ![An order of 898 rupees that waits for approval](docs/images/approval.webp) |
| **Shop by asking.** Ranked products for a request | **The rule steps in.** This order needs the buyer's approval |
| ![The simulated payment page](docs/images/payment.webp) | ![A receipt with approval, payment ID and delivery](docs/images/receipt.webp) |
| **Payment.** Pay, decline or let the link expire | **Receipt.** Who approved it, how it was paid, where it goes |
| ![Spending rules in Settings](docs/images/limits.webp) | ![Audit trail with verified seals](docs/images/audit.png) |
| **Spending rules.** What agents may do alone | **Audit trail.** Every step, checked against its seal |
| ![Store console with a month of sales](docs/images/merchant.png) | ![Orders and refunds of a store](docs/images/orders.webp) |
| **Store console.** Sales, best sellers and payouts | **Orders.** Send them and decide refunds |

<details>
<summary><b>On a phone</b></summary>

| Landing page | Shop | Store console |
| :---: | :---: | :---: |
| <img src="docs/images/phone-home.webp" alt="Landing page on a phone" width="240"> | <img src="docs/images/phone-buyer.webp" alt="Shop on a phone" width="240"> | <img src="docs/images/phone-store.webp" alt="Store console on a phone" width="240"> |

</details>

---

## 2. System Architecture

```mermaid
graph TB
    subgraph Clients["Client Layer"]
        Browser["Web Browser (Next.js + Three.js)"]
        AIAgent["AI Agent (LLM-driven)"]
        MCPClient["MCP Client"]
    end

    subgraph Middleware["Middleware Stack (FastAPI)"]
        CORS["CORS Middleware"]
        ReqID["Request-ID + Security Headers"]
        SizeGuard["1MB Payload Guard"]
        RateLimit["Rate Limiter (slowapi)"]
        JWTAuth["JWT Auth Middleware"]
    end

    subgraph Routes["API Routes /v1/*"]
        AuthR["/auth"]
        MerchR["/merchants"]
        DiscR["/discover"]
        TxnR["/transactions"]
        PayR["/payments"]
        AuditR["/audit"]
        WebhookR["/webhooks"]
        MCPR["/mcp"]
        AnalyticsR["/analytics"]
        BuyersR["/buyers"]
        RefundsR["/refunds"]
        ShopR["/basket · /wishlist · /reviews · /delivery"]
        StoreR["/team · /images · /payouts"]
        AgentsR["/agents"]
    end

    subgraph Services["Service Layer"]
        PolicySvc["Policy Engine"]
        CapSvc["Capability Service"]
        ARMGen["ARM Generator"]
        AIOrch["AI Orchestration"]
        RazorpayAdp["Razorpay Adapter"]
        AuditSvc["Audit Service"]
        AnalyticsSvc["Analytics Service"]
    end

    subgraph Data["Data Layer"]
        Users[("users / buyer_profiles")]
        Merchants[("merchants / products")]
        Transactions[("transactions")]
        Capabilities[("authorization_capabilities")]
        AuditEvents[("audit_events")]
        Webhooks[("webhook_events")]
        Idempotency[("idempotency_records")]
        Refunds[("refunds")]
        RefreshTokens[("refresh_tokens")]
    end

    subgraph Observability["Observability"]
        Sentry["Sentry (errors)"]
        Logs["JSON Structured Logs"]
    end

    Browser --> CORS
    AIAgent --> CORS
    MCPClient --> CORS
    CORS --> ReqID --> SizeGuard --> RateLimit --> JWTAuth
    JWTAuth --> AuthR & MerchR & DiscR & TxnR & PayR & AuditR & WebhookR & MCPR & AnalyticsR & BuyersR & RefundsR & ShopR & StoreR & AgentsR
    TxnR --> AIOrch & PolicySvc & CapSvc
    PayR --> RazorpayAdp & CapSvc
    WebhookR --> RazorpayAdp
    RefundsR --> RazorpayAdp
    ShopR & StoreR & AgentsR --> Data
    MerchR --> ARMGen
    AuditR --> AuditSvc
    AnalyticsR --> AnalyticsSvc
    PolicySvc & CapSvc & ARMGen & AIOrch & RazorpayAdp & AuditSvc & AnalyticsSvc --> Data
    Services --> Sentry
    Services --> Logs

    classDef client fill:#dbeafe,stroke:#3b82f6,stroke-width:2px,color:#0a0a0a
    classDef mw fill:#fef3c7,stroke:#f59e0b,stroke-width:2px,color:#0a0a0a
    classDef route fill:#e0e7ff,stroke:#6366f1,stroke-width:2px,color:#0a0a0a
    classDef svc fill:#dcfce7,stroke:#22c55e,stroke-width:2px,color:#0a0a0a
    classDef data fill:#fce7f3,stroke:#ec4899,stroke-width:2px,color:#0a0a0a
    classDef obs fill:#fff7ed,stroke:#f97316,stroke-width:2px,color:#0a0a0a
    class Browser,AIAgent,MCPClient client
    class CORS,ReqID,SizeGuard,RateLimit,JWTAuth mw
    class AuthR,MerchR,DiscR,TxnR,PayR,AuditR,WebhookR,MCPR,AnalyticsR,BuyersR,RefundsR,ShopR,StoreR,AgentsR route
    class PolicySvc,CapSvc,ARMGen,AIOrch,RazorpayAdp,AuditSvc,AnalyticsSvc svc
    class Users,Merchants,Transactions,Capabilities,AuditEvents,Webhooks,Idempotency,Refunds,RefreshTokens data
    class Sentry,Logs obs
```

```
┌─────────────────────────────────────────────────────────────────────────┐
│              Channels  (Web UI · AI Agent · MCP Client)                 │
├─────────────────────────────────────────────────────────────────────────┤
│                    Middleware Pipeline                                  │
│  CORS → Request-ID → 1MB Guard → Rate Limiter → JWT Auth                │
├─────────────────────────────────────────────────────────────────────────┤
│                    FastAPI Routes  /v1/*                                │
│  /auth  /merchants  /discover  /transactions  /payments                 │
│  /audit  /webhooks  /mcp  /analytics  /buyers  /refunds                 │
│  /basket  /wishlist  /reviews  /delivery  /team  /images  /payouts      │
│  /agents                                                                │
├─────────────────────────────────────────────────────────────────────────┤
│                         Service Layer                                   │
│  AI Orchestration  │  Policy Engine  │  Capability Service              │
│  ARM Generator     │  Razorpay Adapter  │  Audit Service                │
├─────────────────────────────────────────────────────────────────────────┤
│                   Data  (SQLModel + Alembic)                            │
│  SQLite (dev/test)          │  PostgreSQL (prod)                        │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Flow Diagrams

### 3.1 User Request Middleware Stack

```mermaid
sequenceDiagram
    autonumber
    actor C as Client
    participant M as Middleware
    participant R as Route Handler

    C->>+M: HTTP request
    M->>M: Accept or create X-Request-ID
    alt Body over 1 MB
        M-->>C: 413 PAYLOAD_TOO_LARGE
    else OK
        M->>M: CORS for the configured origins
        M->>+R: Forward
        R->>R: Rate limit, on routes that have one (429)
        R->>R: Verify the bearer token, on protected routes (401)
        R->>R: Validate the body (422)
        R-->>-M: Response
        M-->>-C: Response + security headers
    end
```

---

### 3.2 Full Purchase Flow

A purchase takes separate calls, so the buyer or agent sees the options before choosing.

```mermaid
sequenceDiagram
    autonumber
    actor B as Buyer or agent
    participant API as FastAPI
    participant AI as LLM or built-in rules
    participant P as Policy Engine
    participant Rzp as Razorpay

    B->>+API: POST /v1/transactions/intent
    API->>AI: Parse the request into constraints
    API->>API: Search and rank products
    API-->>-B: DRAFT + ranked products

    B->>+API: POST /v1/transactions/select (product, quantity)
    API->>P: Evaluate
    P-->>API: ALLOW, NEEDS_APPROVAL or DENY
    API-->>-B: PENDING_APPROVAL + decision

    opt NEEDS_APPROVAL
        B->>API: POST /v1/transactions/approve
        API-->>B: APPROVED
    end

    B->>+API: POST /v1/payments/payment-link
    API->>API: Lock rows, re-check price and stock
    API->>P: Evaluate again
    API->>API: Issue and consume a one-time capability
    API->>Rzp: Create payment link
    API-->>-B: PAYMENT_LINK_CREATED + link

    B->>Rzp: Pays on the link
    Rzp->>API: Signed webhook (or the buyer calls verify)
    API->>API: RECEIPT_ISSUED, stock reduced
```

---

### 3.3 Transaction State Machine

Transactions move through a 12-state FSM. Illegal transitions are rejected at the model layer.

```mermaid
stateDiagram-v2
    [*] --> DRAFT : Transaction created
    DRAFT --> PENDING_APPROVAL : Policy = NEEDS_APPROVAL
    DRAFT --> APPROVED : Policy = ALLOW (direct)
    DRAFT --> CANCELLED : User cancels

    PENDING_APPROVAL --> APPROVED : Manual approval granted
    PENDING_APPROVAL --> CANCELLED : Approval rejected
    PENDING_APPROVAL --> PAYMENT_LINK_CREATED : Auto-approved path

    APPROVED --> PAYMENT_LINK_CREATED : Razorpay link created
    APPROVED --> CANCELLED : User cancels
    APPROVED --> DRAFT : Price change, reset

    PAYMENT_LINK_CREATED --> PAYMENT_SUCCESS : Webhook confirms payment
    PAYMENT_LINK_CREATED --> PAYMENT_FAILED : Payment declined
    PAYMENT_LINK_CREATED --> PAYMENT_UNKNOWN : Timeout / ambiguous
    PAYMENT_LINK_CREATED --> CANCELLED : Link cancelled

    PAYMENT_SUCCESS --> RECEIPT_ISSUED : Receipt generated
    PAYMENT_FAILED --> RECOVERY_PROPOSED : Recovery flow starts
    PAYMENT_UNKNOWN --> PAYMENT_SUCCESS : Resolved via webhook
    PAYMENT_UNKNOWN --> PAYMENT_FAILED : Resolved as failed
    PAYMENT_UNKNOWN --> PAYMENT_LINK_CREATED : Link is still open
    PAYMENT_UNKNOWN --> RECOVERY_PROPOSED : Unresolvable

    RECEIPT_ISSUED --> [*] : Terminal
    RECOVERY_PROPOSED --> [*] : Terminal
    CANCELLED --> [*] : Terminal
```

---

### 3.4 Policy Engine Decision Tree

The first DENY wins. "Limit" means the lower of the merchant's and the buyer's.

```mermaid
flowchart TD
    Start(["Evaluate purchase"]) --> Avail{"Available and\nenough stock?"}
    Avail -- no --> D1["DENY: PRODUCT_UNAVAILABLE,\nOUT_OF_STOCK or INSUFFICIENT_STOCK"]
    Avail -- yes --> Active{"Store open?"}
    Active -- no --> D2["DENY: MERCHANT_INACTIVE"]
    Active -- yes --> MCat{"Category restricted\nby merchant?"}
    MCat -- yes --> D3["DENY: RESTRICTED_CATEGORY"]
    MCat -- no --> BBlock{"Merchant or category\nblocked by buyer?"}
    BBlock -- yes --> D4["DENY: BUYER_BLOCKED_MERCHANT\nor BUYER_BLOCKED_CATEGORY"]
    BBlock -- no --> Amt{"Amount = price × quantity?"}
    Amt -- no --> D5["DENY: AMOUNT_MISMATCH"]
    Amt -- yes --> Daily{"Within the\ndaily limit?"}
    Daily -- no --> D6["DENY: DAILY_LIMIT_EXCEEDED"]
    Daily -- yes --> Auto{"Within the\nautomatic limit?"}
    Auto -- yes --> ALLOW["ALLOW"]
    Auto -- no --> Thr{"Within the\napproval limit?"}
    Thr -- no --> D7["DENY: OVER_LIMIT,\nEXCEEDS_APPROVAL_THRESHOLD"]
    Thr -- yes --> Appr{"Approved by\nthe buyer?"}
    Appr -- yes --> ALLOW
    Appr -- no --> NEEDS["NEEDS_APPROVAL"]

    classDef deny fill:#fee2e2,stroke:#ef4444,color:#0a0a0a
    classDef allow fill:#dcfce7,stroke:#22c55e,color:#0a0a0a
    classDef pending fill:#fef3c7,stroke:#f59e0b,color:#0a0a0a
    class D1,D2,D3,D4,D5,D6,D7 deny
    class ALLOW allow
    class NEEDS pending
```

The daily limit counts orders paid today and unpaid links that can still be paid. Refunds do not give the amount back.

---

### 3.5 Capability Token Lifecycle

```mermaid
stateDiagram-v2
    [*] --> ACTIVE : Policy ALLOW
    ACTIVE --> CONSUMED : Payment link created
    ACTIVE --> EXPIRED : 15 minutes pass
    ACTIVE --> REVOKED : Order changed or cancelled
    CONSUMED --> [*]
    EXPIRED --> [*]
    REVOKED --> [*]
```

A capability is bound to the buyer, merchant, product, transaction and amount. Any mismatch is refused.

---

### 3.6 Razorpay Webhook Flow

```mermaid
sequenceDiagram
    autonumber
    participant Rzp as Razorpay
    participant API as POST /v1/webhooks/razorpay
    participant DB as Database

    Rzp->>+API: Event + X-Razorpay-Signature
    API->>API: Verify HMAC-SHA256 over the raw body
    alt Signature invalid
        API-->>Rzp: 400
    else Event ID already processed
        API-->>Rzp: 200, nothing changes
    else New event
        API->>DB: Record the event, lock the transaction
        API->>DB: Apply the state change if it is allowed
        API->>DB: Audit event, mark as processed
        API-->>-Rzp: 200
    end
```

---

## 4. Database Schema

39 tables, managed with Alembic migrations.

<details>
<summary><b>Entity relationship diagram</b></summary>

```mermaid
erDiagram
    USERS {
        int id PK
        string user_id UK
        string email UK
        string display_name
        string hashed_password
        string role
        string status
        bool email_verified
        datetime created_at
    }

    BUYER_PROFILES {
        int id PK
        string user_id FK
        int daily_limit_inr
        int per_transaction_auto_limit_inr
        int approval_threshold_inr
        string blocked_categories
        string blocked_merchants
        string default_currency
    }

    MERCHANTS {
        int id PK
        string merchant_id UK
        string name
        string currency
        string description
        string category
        string logo_url
        int max_autonomous_spend_inr
        int approval_threshold_inr
        string restricted_categories
        string refund_authority
        string arm_json
        string arm_version
        bool is_active
        datetime created_at
    }

    PRODUCTS {
        int id PK
        string product_id
        string merchant_id FK
        string name
        string category
        int price_inr
        int inventory_count
        bool availability
        int delivery_sla_days_min
        int delivery_sla_days_max
        string return_policy
        float merchant_rating
        string description
        string image_url
    }

    PRODUCT_OPTIONS {
        int id PK
        string merchant_id FK
        string product_id
        string group_id
        string options_json
    }

    ORDER_LINES {
        int id PK
        string transaction_id FK
        string product_id
        string name
        int quantity
        int unit_price_inr
    }

    ORDER_CHARGES {
        int id PK
        string transaction_id FK
        int items_inr
        int delivery_inr
        int discount_inr
        string discount_code
    }

    STORE_CHARGES {
        int id PK
        string merchant_id FK
        int delivery_fee_inr
        int free_delivery_from_inr
    }

    DISCOUNT_CODES {
        int id PK
        string merchant_id FK
        string code
        int percent
        int amount_inr
        int max_discount_inr
        int min_order_inr
        int max_uses
        bool once_per_buyer
        date last_day
    }

    STORE_TAX {
        int id PK
        string merchant_id FK
        string gstin
        string legal_name
        string address
        string invoice_prefix
        int default_rate_bp
    }

    PRODUCT_TAX {
        int id PK
        string merchant_id FK
        string product_id
        int rate_bp
        string hsn_code
    }

    TAX_DOCUMENTS {
        int id PK
        string merchant_id FK
        string transaction_id FK
        string kind
        string year
        int serial
        string number
        datetime issued_at
        bool cancelled
        string data_json
    }

    PAYOUT_ACCOUNTS {
        int id PK
        string merchant_id FK
        string holder_name
        string ifsc
        string account_encrypted
        string last4
        string updated_by
        datetime updated_at
    }

    ORDER_FEES {
        int id PK
        string transaction_id FK
        int rate_bp
    }

    PAYOUTS {
        int id PK
        string payout_id UK
        string merchant_id FK
        int amount_inr
        string status
        string destination
        string reference
        string created_by
        datetime created_at
        datetime settled_at
    }

    TWO_STEP {
        int id PK
        string user_id FK
        string secret
        datetime enabled_at
        int last_step
        int failures
        datetime locked_until
        datetime created_at
    }

    RECOVERY_CODES {
        int id PK
        string user_id FK
        string code_hash UK
    }

    DEMO_STORES {
        int id PK
        string merchant_id FK
        string owner_id FK
    }
    AUDIT_SEALS {
        int id PK
        string event_id FK
        string transaction_id
        int position
        string digest
        string seal
        string key_id
        string redaction
    }

    CLOSED_STORES {
        int id PK
        string merchant_id FK
        string closed_by FK
        datetime closed_at
    }

    IMAGES {
        int id PK
        string image_id UK
        string merchant_id FK
        string content_type
        bytes data
        datetime created_at
    }

    STOCK_ALERTS {
        int id PK
        string merchant_id FK
        int low_stock_at
    }

    REVIEWS {
        int id PK
        string review_id UK
        string merchant_id FK
        string product_id
        string user_id FK
        int rating
        string comment
        string reply
        datetime created_at
        datetime updated_at
    }

    PRODUCT_RATINGS {
        int id PK
        string merchant_id FK
        string product_id
        int review_count
        float average
    }

    WISHLIST_ITEMS {
        int id PK
        string user_id FK
        string merchant_id FK
        string product_id
        int price_inr
        datetime created_at
    }

    BASKET_ITEMS {
        int id PK
        string user_id FK
        string merchant_id FK
        string product_id
        int quantity
        datetime created_at
    }

    TRANSACTIONS {
        int id PK
        string transaction_id UK
        string correlation_id
        string buyer_id FK
        string buyer_intent
        string parsed_constraints
        string merchant_id FK
        string product_id
        int amount_inr
        string state
        string policy_result
        string policy_reason_codes
        string approval_id
        string razorpay_payment_link_id
        string razorpay_payment_id
        string fingerprint
        string recovery_action
        datetime created_at
    }

    AUTHORIZATION_CAPABILITIES {
        int id PK
        string capability_id UK
        string buyer_id FK
        string merchant_id
        string product_id
        string transaction_id FK
        int amount_inr
        string currency
        string nonce
        string payload_hash
        string status
        datetime expires_at
        datetime consumed_at
        datetime revoked_at
        string revoke_reason
    }

    AUDIT_EVENTS {
        int id PK
        string event_id UK
        string transaction_id
        string correlation_id
        string actor
        string event_type
        string input_summary
        string decision
        string reason_codes
        string policy_result
        string payment_reference
        string next_state
        string result
        string error_code
        string metadata_json
        datetime timestamp
    }

    WEBHOOK_EVENTS {
        int id PK
        string webhook_id UK
        string provider
        string provider_event_id
        string event_type
        string payload_hash
        bool signature_valid
        string processing_status
        string transaction_id FK
        string payment_link_id
        datetime received_at
        datetime processed_at
    }

    IDEMPOTENCY_RECORDS {
        int id PK
        string idempotency_key UK
        string endpoint
        string user_id
        string response_body
        int status_code
        datetime created_at
        datetime expires_at
    }

    REFUNDS {
        int id PK
        string refund_id UK
        string transaction_id FK
        string merchant_id FK
        string buyer_id FK
        int amount_inr
        string reason
        string status
        string provider_refund_id
        string decided_by
        string decision_note
        datetime created_at
        datetime updated_at
    }

    REFRESH_TOKENS {
        int id PK
        string token_hash UK
        string user_id FK
        string family_id
        bool is_revoked
        datetime expires_at
        datetime created_at
    }

    AGENT_KEYS {
        int id PK
        string key_id UK
        string user_id FK
        string name
        string key_hash UK
        string last_four
        int max_order_inr
        int daily_limit_inr
        bool can_approve
        datetime last_used_at
        datetime revoked_at
    }

    AGENT_ORDERS {
        int id PK
        string transaction_id FK
        string key_id FK
    }

    DELIVERIES {
        int id PK
        string transaction_id FK
        string buyer_id FK
        string recipient_name
        string city
        string postal_code
        string status
        string carrier
        string tracking_number
        datetime shipped_at
        datetime delivered_at
    }

    EMAIL_TOKENS {
        int id PK
        string token_hash UK
        string user_id FK
        string purpose
        datetime expires_at
        datetime used_at
    }

    MERCHANT_INVITES {
        int id PK
        string token_hash UK
        string merchant_id FK
        string role
        string created_by FK
        datetime expires_at
        datetime used_at
    }

    MERCHANT_USERS {
        int id PK
        string merchant_id FK
        string user_id FK
        string role
        datetime created_at
    }

    USERS ||--o| BUYER_PROFILES : "has profile"
    USERS ||--o{ TRANSACTIONS : "initiates"
    USERS ||--o{ REFRESH_TOKENS : "holds"
    USERS ||--o{ MERCHANT_USERS : "belongs to"
    MERCHANTS ||--o{ PRODUCTS : "lists"
    MERCHANTS ||--o{ PRODUCT_OPTIONS : "groups products with"
    MERCHANTS ||--o{ TRANSACTIONS : "receives"
    MERCHANTS ||--o{ MERCHANT_USERS : "has staff"
    TRANSACTIONS ||--o{ ORDER_LINES : "contains"
    TRANSACTIONS ||--o| ORDER_CHARGES : "adds up by"
    TRANSACTIONS ||--o{ TAX_DOCUMENTS : "invoiced by"
    USERS ||--o| TWO_STEP : "protects sign-in with"
    USERS ||--o{ RECOVERY_CODES : "keeps"
    USERS ||--o{ REVIEWS : "writes"
    USERS ||--o{ WISHLIST_ITEMS : "saves"
    AUDIT_EVENTS ||--o| AUDIT_SEALS : "is sealed by"
    MERCHANTS ||--o| CLOSED_STORES : "ends as"
    MERCHANTS ||--o| DEMO_STORES : "may be"
    MERCHANTS ||--o{ IMAGES : "uploads"
    MERCHANTS ||--o| STOCK_ALERTS : "is warned by"
    MERCHANTS ||--o{ REVIEWS : "is reviewed in"
    MERCHANTS ||--o{ PRODUCT_RATINGS : "is rated by"
    MERCHANTS ||--o| PAYOUT_ACCOUNTS : "is paid to"
    MERCHANTS ||--o{ PAYOUTS : "receives"
    TRANSACTIONS ||--o| ORDER_FEES : "is charged"
    MERCHANTS ||--o| STORE_TAX : "registered with"
    MERCHANTS ||--o{ PRODUCT_TAX : "taxes products with"
    MERCHANTS ||--o| STORE_CHARGES : "charges"
    MERCHANTS ||--o{ DISCOUNT_CODES : "offers"
    USERS ||--o{ BASKET_ITEMS : "puts aside"
    TRANSACTIONS ||--o{ AUTHORIZATION_CAPABILITIES : "backed by"
    USERS ||--o{ AGENT_KEYS : "gives access with"
    AGENT_KEYS ||--o{ AGENT_ORDERS : "started"
    TRANSACTIONS ||--o| AGENT_ORDERS : "may have"
    TRANSACTIONS ||--o| REFUNDS : "may have"
    TRANSACTIONS ||--o| DELIVERIES : "is sent as"
    USERS ||--o{ EMAIL_TOKENS : "confirms with"
    MERCHANTS ||--o{ MERCHANT_INVITES : "invites staff with"
    TRANSACTIONS ||--o{ AUDIT_EVENTS : "generates"
    TRANSACTIONS ||--o{ WEBHOOK_EVENTS : "triggered by"
```

</details>

<details>
<summary><b>What each table holds</b></summary>

| Table | Rows | Key Columns | Notes |
| :--- | :--- | :--- | :--- |
| `users` | Users + agents | `user_id`, `role`, `status` | 5 RBAC roles |
| `buyer_profiles` | Spend prefs | `daily_limit_inr`, `blocked_categories` | 1:1 with users |
| `merchants` | Merchants | `max_autonomous_spend_inr`, `arm_json` | ARM cached on row |
| `products` | Catalog items | `price_inr`, `availability`, `delivery_sla_days_min/max` | Unique per `product_id + merchant_id` |
| `product_options` | Sizes and colours | `group_id`, `options_json` | One per product. The same group means the same thing in another size or colour |
| `transactions` | Purchase intents | `state`, `fingerprint`, `correlation_id` | 12-state FSM |
| `order_lines` | Products of an order | `product_id`, `quantity`, `unit_price_inr` | Name and price as ordered. Older orders have none and use the product on the transaction |
| `order_charges` | How a total adds up | `items_inr`, `delivery_inr`, `discount_inr` | Total = products + delivery − discount |
| `store_charges` | Delivery fee of a store | `delivery_fee_inr`, `free_delivery_from_inr` | No row means free delivery |
| `discount_codes` | Codes of a store | `code`, `percent` or `amount_inr`, `max_uses`, `last_day` | Uses are counted from paid and payable orders, so a cancelled order gives its use back |
| `store_tax` | GST registration of a store | `gstin`, `invoice_prefix`, `default_rate_bp` | No row means no invoices |
| `product_tax` | GST rate and HSN code of a product | `rate_bp`, `hsn_code` | Rates are hundredths of a percent. No rate means the store's default |
| `tax_documents` | Invoices and credit notes | `number`, `serial`, `data_json` | Numbers have no gaps per store, kind and financial year. The content is kept as issued |
| `payout_accounts` | Bank account of a store | `account_encrypted`, `last4` | The number is encrypted. Only the store's owner can change it |
| `order_fees` | The platform's share of an order | `rate_bp` | Fixed when the buyer pays. Orders without a row are free of it |
| `payouts` | Transfers to stores | `amount_inr`, `status`, `reference` | At most one `PENDING` per store |
| `closed_stores` | Stores that were closed for good | `closed_by`, `closed_at` | The store's row stays, because orders point to it. Its catalog, bank account and team are deleted |
| `demo_stores` | Stores made for demo visitors | `merchant_id`, `owner_id` | Only the visitor who tries one sees it in search |
| `images` | Pictures that stores upload | `content_type`, `data` | JPEG, PNG or WebP up to 1 MB. Unused ones are removed after a day |
| `stock_alerts` | When a store gets an email about low stock | `low_stock_at` | Without a row: 5. Empty: never |
| `reviews` | What buyers think of products they received | `rating`, `comment`, `reply` | One per buyer and product |
| `product_ratings` | Sum of a product's reviews | `review_count`, `average` | Sizes and colours share theirs. Ranking starts at 4 stars and moves with reviews |
| `wishlist_items` | Products saved for later | `price_inr` | The price when it was saved |
| `basket_items` | Products put aside | `merchant_id`, `product_id`, `quantity` | Prices are always read from the catalog |
| `authorization_capabilities` | Payment gates | `payload_hash`, `nonce`, `status` | Cryptographically bound |
| `audit_events` | Append-only log | `event_type`, `decision`, `reason_codes` | Changed only to remove personal data when a buyer deletes their account |
| `audit_seals` | Proof that events are as they were recorded | `position`, `digest`, `seal`, `redaction` | One per event, chained per order |
| `webhook_events` | Provider events | `signature_valid`, `processing_status` | Unique on `provider + provider_event_id` |
| `idempotency_records` | Replay cache | `idempotency_key`, `response_body`, `status_code` | Expire after 24 h |
| `deliveries` | Addresses and shipping | `status`, `carrier`, `tracking_number` | One per transaction. Merchants see the address once the order is paid |
| `refunds` | Refund requests | `status`, `decided_by`, `provider_refund_id` | At most one per transaction |
| `two_step` | Two-step sign-in of an account | `secret`, `enabled_at`, `last_step`, `locked_until` | The secret is encrypted. A code works once, and 10 wrong ones lock it for 15 minutes |
| `recovery_codes` | Sign in once without the app | `code_hash` | Stored as hashes, deleted when used |
| `email_tokens` | Password reset and confirmation links | `token_hash`, `purpose`, `expires_at`, `used_at` | Single use, stored as hashes |
| `refresh_tokens` | Auth tokens | `token_hash`, `is_revoked`, `expires_at` | Long-lived, revocable |
| `merchant_users` | Staff mapping | `merchant_id`, `user_id`, `role` | RBAC for merchant staff |
| `agent_keys` | Access for AI agents | `key_hash`, `max_order_inr`, `daily_limit_inr`, `revoked_at` | Stored as hashes. The lower of the key's and the buyer's limits counts |
| `agent_orders` | Which key started an order | `transaction_id`, `key_id` | At most one per transaction |
| `merchant_invites` | Links to join a store | `token_hash`, `role`, `expires_at`, `used_at` | Single use, 7 days, stored as hashes |

</details>

---

## 5. API Reference

All paths except health start with `/v1`. The running API has full request and response details at `/docs` (demo and sandbox modes).

<details>
<summary><b>Accounts</b></summary>

| Method | Path | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/auth/signup` | No | Create a buyer or merchant account |
| `POST` | `/auth/login` | No | Get access and refresh tokens. `code` is needed with two-step sign-in |
| `POST` | `/auth/demo` | No | Start a throwaway session (demo mode only). `role` is `buyer` or `store`, which comes with a month of invented sales |
| `POST` | `/auth/refresh` | No | Swap a refresh token for new tokens |
| `POST` | `/auth/logout` | Yes | Revoke this access token and all refresh tokens |
| `GET` `PATCH` | `/auth/me` | Yes | Read or update your profile |
| `POST` | `/auth/delete-account` | Yes | Delete your account and personal data, after checking the password |
| `POST` | `/auth/forgot-password`, `/auth/reset-password` | No | Email a link, then choose a new password with it |
| `POST` | `/auth/verify-email`, `/auth/resend-verification` | No / Yes | Confirm your email address |
| `POST` | `/auth/change-password` | Yes | Change password, sign out other devices and revoke agent keys |
| `GET` | `/auth/two-step` | Yes | Whether two-step sign-in is on |
| `POST` | `/auth/two-step/start`, `/confirm` | Yes | Set it up with your password, then with the first code |
| `POST` | `/auth/two-step/recovery-codes`, `/disable` | Yes | Get new recovery codes, or turn it off, with password and code |
| `GET` `POST` | `/agents/keys` | Yes | List agent keys, or create one after checking the password |
| `DELETE` | `/agents/keys/{key_id}` | Yes | Revoke an agent key |
| `GET` `PUT` | `/buyers/me/policy` | Yes | Read or update your spending limits |

</details>

<details>
<summary><b>Merchants and discovery</b></summary>

| Method | Path | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/merchants/` | No | List merchants (policy fields removed) |
| `GET` | `/merchants/mine` | Yes | Your stores, with policies |
| `GET` | `/merchants/{id}` | No | Merchant and its products |
| `PATCH` | `/merchants/{id}` | Manager | Update details, pause or reopen |
| `PUT` | `/merchants/{id}/policy` | Manager | Update limits, restricted categories and refund rule |
| `PUT` `DELETE` | `/merchants/{id}/products/{product_id}` | Manager | Save or remove one product |
| `POST` | `/merchants/import` | Manager | Import a catalog and create the manifest |
| `GET` | `/merchants/{id}/arm` | No | ARM manifest |
| `GET` | `/merchants/{id}/pricing` | Store | Delivery fee, and discount codes with their uses |
| `PUT` | `/merchants/{id}/pricing/delivery` | Manager | Set the delivery fee |
| `PUT` `DELETE` | `/merchants/{id}/pricing/discounts/{code}` | Manager | Save or remove a discount code |
| `GET` `PUT` `DELETE` | `/merchants/{id}/tax` | Manager | GST details. With them, paid orders get invoices |
| `GET` | `/merchants/{id}/tax/documents.csv` | Manager | Invoices and credit notes of one month |
| `GET` | `/reviews/products/{merchant}/{product}` | — | Reviews of a product |
| `PUT` | `/reviews/products/{merchant}/{product}` | Buyer | Review a product that arrived, or change the review |
| `GET` | `/reviews/orders/{transaction}` | Buyer | What can be reviewed in an order |
| `GET` | `/reviews/stores/{id}` | Store | All reviews of a store |
| `PUT` | `/reviews/{id}/reply` | Store | Answer a review |
| `DELETE` | `/reviews/{id}` | Author, platform admin | Delete a review |
| `GET` | `/wishlist` | Yes | Saved products |
| `PUT` `DELETE` | `/wishlist/{merchant}/{product}` | Yes | Save or remove a product |
| `GET` | `/merchants/{id}/closing` | Owner | What has to happen before the store can be closed |
| `POST` | `/merchants/{id}/close` | Owner | Close the store for good, after checking the password |
| `POST` | `/merchants/{id}/images` | Owner, admin | Upload a picture. The body is the file |
| `GET` | `/images/{image_id}` | No | Show an uploaded picture |
| `GET` `PUT` | `/merchants/{id}/stock-alert` | Store | When you get an email about low stock |
| `GET` | `/merchants/{id}/payouts` | Manager | Balance, bank account and payouts |
| `PUT` | `/merchants/{id}/payouts/account` | Owner | Set the bank account |
| `GET` `POST` | `/payouts/` | Platform admin | Stores that are owed money, and start a payout |
| `POST` | `/payouts/{id}/paid`, `/payouts/{id}/cancel` | Platform admin | Enter the bank's reference, or give the money back to the balance |
| `GET` | `/merchants/{id}/team` | Store | People who work for the store |
| `POST` | `/merchants/{id}/team/invites` | Owner | Create an invitation link |
| `DELETE` | `/merchants/{id}/team/invites/{invite_id}` | Owner | Cancel an unused invitation link |
| `PATCH` `DELETE` | `/merchants/{id}/team/{user_id}` | Owner | Change a role, or remove someone (anyone but the owner can leave) |
| `POST` | `/merchants/{id}/team/{user_id}/make-owner` | Owner | Hand the store to someone in the team |
| `POST` | `/team/preview`, `/team/join` | No / Yes | See what an invitation is for, then accept it |
| `GET` | `/discover/` | No | Search products by constraints |
| `GET` | `/discover/categories` | No | List categories |

*Manager* means an owner or admin of that store, or a platform admin.

</details>

<details>
<summary><b>Transactions, payments and refunds</b></summary>

| Method | Path | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/transactions/intent` | Yes | Parse a request and rank products |
| `POST` | `/transactions/` | Yes | Order one or more known products of a store |
| `POST` | `/transactions/select` | Yes | Choose a product and quantity |
| `POST` | `/transactions/policy/evaluate` | Yes | Preview the policy decision |
| `POST` | `/transactions/approve` | Yes | Approve a pending order |
| `POST` | `/transactions/{id}/reorder` | Yes | Start a new order for the same products |
| `GET` | `/transactions/` | Yes | List, search and filter |
| `GET` | `/transactions/{id}` | Yes | One transaction |
| `GET` | `/transactions/export.csv` | Yes | Download as CSV |
| `GET` | `/basket` | Yes | Your basket, grouped by store |
| `PUT` `DELETE` | `/basket/{merchant_id}/{product_id}` | Yes | Put a product in, change its quantity, or take it out |
| `POST` | `/basket/{merchant_id}/checkout` | Yes | Order everything from one store |
| `POST` | `/payments/payment-link` | Yes | Create the payment link (supports `Idempotency-Key`) |
| `POST` | `/payments/verify/{id}` | Yes | Ask the provider for the payment status |
| `POST` | `/payments/cancel/{id}` | Yes | Cancel an unpaid order |
| `GET` | `/payments/receipt/{id}` | Yes | Machine-readable receipt |
| `POST` | `/payments/simulate/{id}` | Yes | Choose the outcome of a simulated payment (demo only) |
| `GET` | `/delivery/address` | Yes | The address of your latest order |
| `GET` | `/delivery/{id}` | Yes | Delivery status of an order |
| `PUT` | `/delivery/{id}/address` | Buyer | Set the address, until the order is sent |
| `POST` | `/delivery/{id}/ship` | Store | Mark as sent, or correct the tracking details |
| `POST` | `/delivery/{id}/delivered` | Yes | Confirm that an order arrived |
| `POST` `GET` | `/refunds/` | Yes | Request or list refunds |
| `POST` | `/refunds/{id}/approve`, `/refunds/{id}/reject` | Manager | Decide a refund |

</details>

<details>
<summary><b>Audit, analytics, webhooks and MCP</b></summary>

| Method | Path | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/audit/` | Yes | Recent events |
| `GET` | `/audit/{id}` | Yes | Timeline by correlation or transaction ID |
| `GET` | `/analytics/{merchant_id}/overview` | Yes | Totals and visibility score |
| `GET` | `/analytics/{merchant_id}/visibility` | Yes | Score breakdown and tips |
| `GET` | `/analytics/{merchant_id}/transactions/breakdown` | Yes | Count by state |
| `GET` | `/analytics/{merchant_id}/timeseries` | Yes | Orders and revenue per day, best sellers |
| `POST` | `/webhooks/razorpay` | Signature | Razorpay events |
| `POST` | `/mcp` | Yes | MCP over JSON-RPC 2.0 |
| `GET` | `/mcp/tools` | No | Tool list |
| `POST` | `/mcp/tools/call` | Yes | Call one tool over plain REST |

</details>

<details>
<summary><b>The 17 MCP tools</b></summary>

| Step | Tool | What it does |
| :--- | :--- | :--- |
| Find | `discover_products` | Search products by category, price, delivery time and keywords |
| | `list_merchants` | List open stores |
| | `get_merchant_arm` | Read a store's manifest |
| Order | `process_purchase_intent` | Turn a request in plain words into ranked products and a draft order |
| | `select_product` | Choose a product, and see what the rules say |
| | `create_order` | Order known products of one store, without a search |
| | `set_delivery_address` | Say where the order goes |
| | `cancel_order` | Cancel an unpaid order |
| Decide | `evaluate_policy` | Ask what the rules would decide, without ordering |
| | `approve_transaction` | Record the buyer's approval, if the key may do that |
| Pay | `create_payment_link` | Create the link on which a person pays |
| | `verify_payment` | Check whether it was paid |
| | `get_receipt` | Read the receipt |
| | `request_refund` | Ask for all or part of the money back |
| Look back | `get_transaction` | Read one order |
| | `list_transactions` | List orders |
| | `get_audit_timeline` | Read every recorded step of an order |

</details>

> Give agents a key from Settings, not a buyer's token: a token acts as that buyer everywhere, including approving orders. Only the payment itself always needs a person, on the Razorpay page.

### Health

`GET /health` (liveness and mode), `GET /ready` (checks the database), `GET /` (version).

### Example

```bash
curl -X POST http://localhost:8000/v1/transactions/intent \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message": "2 packs of turmeric under 500"}'
```

Every error has the same shape:

```json
{
  "error": {
    "code": "POLICY_DENIED",
    "message": "Amount ₹2097 exceeds approval threshold ₹1500.",
    "request_id": "req_a1b2c3d4",
    "details": { "reason_codes": ["OVER_LIMIT", "EXCEEDS_APPROVAL_THRESHOLD"] }
  }
}
```

---

## 6. Security Architecture

```mermaid
flowchart TD
    Req["Incoming Request"] --> CORS["CORS\n(env-aware origin list)"]
    CORS --> RID["Inject X-Request-ID\n+ Security Response Headers"]
    RID --> SIZE{"Content-Length\n> 1 MB?"}
    SIZE -- yes --> E413["413 Payload Too Large"]
    SIZE -- no --> RL["Rate Limiter\n(per route, per IP)"]
    RL --> RLCheck{"Limit\nexceeded?"}
    RLCheck -- yes --> E429["429 Too Many Requests\n+ Retry-After"]
    RLCheck -- no --> JWT["JWT Verify\n(HS256, expiry check)"]
    JWT --> JWTCheck{"Token\nvalid?"}
    JWTCheck -- no --> E401["401 Unauthorized"]
    JWTCheck -- yes --> Pydantic["Pydantic Schema Validation"]
    Pydantic --> PydCheck{"Schema\nvalid?"}
    PydCheck -- no --> E422["422 Unprocessable Entity"]
    PydCheck -- yes --> Handler["Route Handler"]
    Handler --> Idem{"Idempotency-Key\ncollision?"}
    Idem -- yes --> Replay["Return cached response\n(no DB mutation)"]
    Idem -- no --> Policy["Policy Engine"]

    classDef err fill:#fee2e2,stroke:#ef4444,color:#0a0a0a
    classDef ok fill:#dcfce7,stroke:#22c55e,color:#0a0a0a
    class E413,E429,E401,E422 err
    class Handler,Policy,Replay ok
```

**Response security headers on every request:**

| Header | Value |
| :--- | :--- |
| `X-Request-ID` | Unique per request, echoed back |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `X-XSS-Protection` | `0` (CSP is the real defense) |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Cache-Control` | `no-store` |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` (prod only) |

---

## 7. Analytics & Visibility Scoring

The visibility score runs from 0 to 100. It uses only stored data, never the LLM.

| Part | Points | Based on |
| :--- | :---: | :--- |
| Catalog | 25 | Number of products, descriptions with images, share in stock |
| Policy | 20 | Limits, restricted categories, refund rule, store description and category |
| Orders | 25 | Volume and success rate over the last 30 days |
| Manifest freshness | 15 | Time since the store or a product last changed |
| Account | 15 | Store open, logo, time on the platform |

`GET /v1/analytics/{merchant_id}/visibility` returns the breakdown and tips for improving it.

---

## 8. CI Workflow

`.github/workflows/ci.yml` runs on pushes to `main` and `develop`, and on every pull request.

| Job | What it checks |
| :--- | :--- |
| Lint and types | Ruff and mypy |
| Tests | The full pytest suite on in-memory SQLite, with Python 3.12 and 3.15 |
| PostgreSQL and Redis | Migrations up, `alembic check`, down and up again, then concurrency tests with real row locks and shared rate limits |
| Dependency audit | pip-audit (a warning, not a failure) |
| Docker | Starts everything with `docker compose` and checks the web app and API, also after a restart |
| Frontend | `tsc`, ESLint and `next build` |
| Browser | 34 Playwright tests: shopping, refunds, stores, accounts and agent keys |

`wake-demo.yml` wakes the free demo server every morning. For what happens after a merge, see [Deployment](#13-deployment).

---

## 9. Quick Start — Local Development

You need Python 3.12+ and Node.js 20.9+. No API keys are needed: demo mode seeds three merchants and simulates payments.

```bash
git clone https://github.com/simply-mihir/AgentSetu.git
cd AgentSetu
./start.sh
```

Web app: <http://localhost:3001> · API docs: <http://localhost:8000/docs>. If a port is taken, the next free one is used and printed. Set `FRONTEND_PORT` or `BACKEND_PORT` to choose.

### By hand

```bash
# API
cd services/api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload
```

```bash
# Web app, in a second terminal: http://localhost:3000
cd apps/web
npm install
npm run dev
```

### Everything in Docker

```bash
docker compose up --build
```

Starts the web app, API, PostgreSQL and Redis, and applies migrations. Put Razorpay test keys or a model key in a `.env` file next to `docker-compose.yml` to use them.

### Real payments and AI

Set your Razorpay **test** keys and an OpenAI-compatible key in `services/api/.env`. Live keys are refused unless `APP_MODE=production`. Missing tables are created automatically outside production. In production, run `python migrate.py` first. The Docker image does it at every start.

---

## 10. Running Tests

```bash
cd services/api && source .venv/bin/activate
pytest ../../tests
```

The concurrency tests use SQLite by default. To test real row locks, point them at an empty scratch PostgreSQL database:

```bash
CONCURRENCY_DATABASE_URL=postgresql://user:pass@localhost:5432/scratch pytest ../../tests/integration/test_concurrency.py
```

Web app checks, from `apps/web`: `npx next typegen && npx tsc --noEmit`, `npm run lint`, `npm run build`.

### Browser tests

Playwright signs up, shops, pays, ships, refunds, resets a password and uses two-step sign-in in a real browser. It starts its own API and web app with an empty database and simulated payments, and never uses the services in your `.env`.

```bash
cd services/api && source .venv/bin/activate && cd ../../apps/web
npx playwright install chromium   # once, or set PLAYWRIGHT_CHANNEL=chrome to use your own Chrome
npm run test:browser
```

---

## 11. Project Structure

```text
AgentSetu/
├── start.sh                    # Runs the API and the web app
├── render.yaml                 # The API on Render's free plan
├── docker-compose.yml          # Web app, API, PostgreSQL and Redis
├── apps/web/                   # Next.js 16 + Tailwind + Three.js
│   ├── app/                    # Pages: buyer, orders, receipt, payment, merchant, audit, settings, auth
│   ├── components/             # ui, motion, buyer, orders, merchant, audit, settings, landing, world and three (3D)
│   ├── e2e/                    # Browser tests
│   └── lib/                    # API client, session, auth context, order helpers
├── services/api/               # FastAPI
│   ├── main.py                 # App, middleware, error handlers, demo seeding
│   ├── config.py               # Settings
│   ├── routes/                 # HTTP only: auth, limits, request and response shapes
│   ├── services/               # Business rules
│   │   ├── purchase.py         # Select, approve, create payment link
│   │   ├── settlement.py       # Payment results, cancellation, refunds
│   │   ├── catalog.py          # Search
│   │   ├── access.py           # Who may see or change what
│   │   └── visibility_score.py
│   ├── policy/engine.py        # The deterministic gate
│   ├── capability/service.py   # One-time payment authorizations
│   ├── ai/                     # LLM calls and the built-in request parser
│   ├── arm/                    # Manifest and catalog schemas
│   ├── mcp/                    # MCP tools
│   ├── payments/               # Razorpay adapter and its demo stand-in
│   ├── models/  auth/  audit/  utils/  data/
│   └── migrations/             # Alembic
├── tests/                      # unit, integration, security
├── docs/                       # Architecture, development, hosting, security
├── .github/workflows/          # Checks, and the morning wake-up of the demo
└── scripts/production-check.sh # Checks a deployed API
```

---

## 12. Environment Configuration

Copy `services/api/.env.example` to `.env`. Everything is optional in demo mode.

| Variable | Purpose | Default |
| :--- | :--- | :--- |
| `APP_MODE` | `demo`, `sandbox` or `production` | `demo` |
| `DATABASE_URL` | SQLite or PostgreSQL URL | `sqlite:///./agentsetu.db` |
| `SECRET_KEY` | Signs tokens. Required outside demo mode | — |
| `ENCRYPTION_KEY` | Encrypts bank account numbers and two-step sign-in. If it changes, stores enter their account again, and people with two-step sign-in need a recovery code | Derived from `SECRET_KEY` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token lifetime | `1440` |
| `BASE_URL` | Public address of the API. Links to uploaded pictures follow it when it changes. On Render it is found by itself | `http://localhost:8000` |
| `FRONTEND_URL` | Where buyers return after paying | First CORS origin |
| `CORS_ORIGINS` | Allowed web origins, comma-separated | `http://localhost:3000,http://localhost:3001` |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` | Without them, demo payments are simulated | Demo values |
| `RAZORPAY_WEBHOOK_SECRET` | Verifies webhooks | Demo value |
| `RAZORPAY_PAYMENT_CALLBACK_URL` | Page that buyers return to after paying | `/payment/callback` on `FRONTEND_URL` |
| `PAYMENT_CHECK_MINUTES` | How often to ask Razorpay about unpaid orders, in case a webhook was missed. `0` turns it off | `5` |
| `JOBS_IDLE_MINUTES` | Pause background jobs when nobody used the API for this long, so that a free database can sleep. `0` means never | `0` |
| `AWAKE_HOURS` | Hours in India, such as `8-24`, when the API calls itself so that a free host does not stop it. Empty means never | |
| `PORT`, `WEB_CONCURRENCY` | Port and number of workers of `serve.py`, which the Docker image starts | `8000`, `2` |
| `PLATFORM_FEE_PERCENT` | Kept from each new order | `2` |
| `AUTOMATIC_PAYOUTS` | Pay stores through a simulated bank. Only in demo mode and never with live keys | `true` |
| `PAYOUT_HOLD_DAYS` | A store's money is ready this many days after it sent the order | `7` |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` | Any OpenAI-compatible provider. Without a key, built-in rules parse requests | `gpt-4o-mini` |
| `SCORE_WEIGHT_PRICE`, `SCORE_WEIGHT_DELIVERY`, `SCORE_WEIGHT_RATING`, `SCORE_WEIGHT_POLICY` | How much each part counts when products are ranked | `0.45`, `0.25`, `0.20`, `0.10` |
| `REDIS_URL` | Shares rate limits and signed-out tokens between server processes. If it is unreachable, each process counts on its own | — |
| `SENTRY_DSN` | Error tracking | — |
| `LOG_FORMAT` | `text` or `json` | `text` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | Any email provider with SMTP. Without them the app sends no email and hides "Forgot password?" | Port `587` |
| `SMTP_STARTTLS` | Turn off only for a mail server on the same machine | `true` |
| `EMAIL_FROM` | Sender, such as `AgentSetu <orders@example.com>`. Your provider must allow it | `SMTP_USERNAME` |
| `EMAIL_FILE_DIR` | Development only: save emails in this folder instead of sending them | — |

The web app reads `NEXT_PUBLIC_API_URL` when it is built (default `http://localhost:8000`).

---

## 13. Deployment

The public demo runs on free plans:

| Part | Host | New versions |
| :--- | :--- | :--- |
| Web app | Vercel | After each merge to `main` |
| API | Render, from [render.yaml](render.yaml) | After each merge to `main`, once every check passes |
| Database | Neon PostgreSQL | Migrations run when the API starts |

- To put your own copy online, follow [docs/HOSTING.md](docs/HOSTING.md). It takes about 20 minutes and no payment method.
- For real payments, work through [DEPLOY.md](DEPLOY.md) first.
- To check a deployed API, run `./scripts/production-check.sh https://your-api.example.com`.

---

## 14. Limitations

- **It is a simulation.** The demo moves no real money, and payouts go to a simulated bank.
- **No courier is connected.** Stores enter tracking details themselves. The three built-in stores send their orders automatically.
- **India only.** Prices are in rupees, addresses need a PIN code, and invoices follow GST.
- **The free server sleeps at night.** Between midnight and 8:00 in India, the first page may take about a minute.
- **The seals show changes, they do not prevent them.** To also prove that nothing was cut off the end of the trail, keep a copy of the latest seal elsewhere.

---

## 15. More Documentation

| Document | What it covers |
| :--- | :--- |
| [Architecture](docs/ARCHITECTURE.md) | How the parts fit together, and which rules never change |
| [Security](docs/SECURITY.md) | Threats, and what protects against them |
| [Development](docs/DEVELOPMENT.md) | Setting up, testing and changing the project |
| [Hosting](docs/HOSTING.md) | The free public demo |
| [Production](DEPLOY.md) | What real payments would need |

---

## 16. License

**Proprietary — All Rights Reserved.**

Copyright (c) 2026 Prateek Raushan. This software may not be copied, modified, distributed, or used in any form without the express written permission of the author. See [LICENSE](LICENSE) for full terms.

---

<div align="center">
  <sub>Built by <a href="https://github.com/simply-mihir">@simply-mihir</a></sub>
</div>
