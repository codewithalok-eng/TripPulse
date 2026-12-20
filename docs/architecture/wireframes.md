# TripPulse — Role Scopes, Onboarding Roadmap & Screen Wireframes

Every user sees **`Logged in as: <Role Name> (<ROLE_CODE>)`** and their exact permission scope in both the sidebar and main workspace header ([`rbac.py`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/frontend/streamlit_app/rbac.py), [`app.py`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/frontend/streamlit_app/app.py)), backed by strict API RBAC checks on `/api/v1/`.

---

## 1. User Onboarding Roadmap

```text
All Users: Register (POST /api/v1/auth/register/) -> Verify Email Token (/auth/verify-email/) -> Login (/auth/login/)
                                     |
         +---------------------------+---------------------------+
         v                                                       v
Path A: Self-Serve Founder (ORG_OWNER)            Path B: Invited Staff (Admin / Manager / Sales)
  Create Organization (/api/v1/organizations/)       Owner/Admin invites via Team & Invites
  -> Assigned Role: ORG_OWNER                        (POST /api/v1/organizations/{id}/invitations/)
  -> Configure Hotel + Search Dates + Keywords       -> Invited user verifies matching email
  -> Upgrade Plan & Invite Team                      -> Accepts token (/organizations/invitations/accept/)
```

- **Platform Super Admin (`is_super_admin=True`)**: Provisioned internally via CLI (`manage.py createsuperuser` with `is_super_admin=True`, or `seed_demo_data` in `DEBUG=True`) and is **not** attached to any hotel organization by default.

---

## 2. Role Permission Matrix (`ROLE_PERMISSION_CATALOG`)

| Capability | `SUPER_ADMIN` | `ORG_OWNER` | `ORG_ADMIN` | `HOTEL_MANAGER` | `HOTEL_SALES_EXEC` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Platform Console (All Orgs / All Hotels / Plans / Sources / Audit)** | Yes | No | No | No | No |
| **Overview KPIs & Charts (`org.view`)** | — | Yes | Yes | Yes | Yes |
| **Qualified Leads & Evidence (`leads.view`)** | — | Yes | Yes | Yes | Yes |
| **CRM Status, Notes & Booking Value (`crm.manage`)** | — | Yes | Yes | Yes | Yes |
| **Assign Leads to Staff (`leads.assign`)** | — | Yes | Yes | Yes | No (`403`) |
| **Export Filtered Excel `.xlsx` (`reports.export`)** | — | Yes | Yes | Yes | No (`403`) |
| **Run Web & Social Searches (`search.manage`)** | — | Yes | Yes | Yes | No (`403`) |
| **Manage Hotels, Configs & Keywords (`hotels.manage`)** | — | Yes | Yes | Yes | No (`403`) |
| **Invite Staff & Change Roles (`members.manage`)** | — | Yes | Yes *(non-owner)* | No (`403`) | No (`403`) |
| **Billing & Plan Checkout (`billing.manage`)** | — | Yes | No (`403`) | No (`403`) | No (`403`) |

---

## 3. Role-Wise Screen Wireframes

### 1. `SUPER_ADMIN` — TripPulse SaaS Platform Admin (`admin@trippulse.demo`)
Lands directly on **`Super Admin`** ([`views/super_admin.py`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/frontend/streamlit_app/views/super_admin.py)).

```text
+----------------------------------------------------------------------------------+
| SIDEBAR                     |  Logged in as: TripPulse SaaS Super Admin          |
|-----------------------------|  SAAS PLATFORM SUPER ADMIN CONSOLE                 |
| TripPulse Platform Admin    |----------------------------------------------------|
| [Logged in as: SUPER_ADMIN] |  [Organizations: 2] [Active Hotels: 3]             |
|                             |  [AI Cost (USD): $0.00] [Paid Revenue: INR 0.00]   |
| Navigation:                 |----------------------------------------------------|
|  (*) Super Admin            |  Tabs: [Organizations] [All Hotels] [Plans]        |
|  ( ) Website Tour           |        [Sources] [Failed Jobs] [Audit Logs]        |
|                             |  - Organizations: List + Suspend / Activate Org    |
| [ Sign Out ]                |  - All Hotels: Org, Hotel, City, Rooms, Cap, Active|
|                             |  - Plans & Sources: Edit limits, pricing, active   |
+----------------------------------------------------------------------------------+
```

### 2. `ORG_OWNER` — Organization Owner (`owner@nexushospitality.demo`)
Full workspace including **`Billing & Plan`** and **`Team & Invites`** ([`views/team.py`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/frontend/streamlit_app/views/team.py)).

```text
+----------------------------------------------------------------------------------+
| SIDEBAR                     |  Logged in as: Organization Owner (ORG_OWNER)      |
|-----------------------------|  [Guided Tour Banner (if active)]                  |
| Aarav Verma                 |----------------------------------------------------|
| Org: [Nexus Hospitality v]  |  Screens Available:                                |
| [ Start Website Tour ]      |  - Overview: Multi-hotel KPIs & daily trend chart  |
| Navigation:                 |  - Qualified Leads: Filter + Export .xlsx +        |
|  (*) Overview               |    Lead Detail + Assign Lead + CRM Status/Notes    |
|  ( ) Qualified Leads        |  - CRM Performance: Team conversion report         |
|  ( ) CRM Performance        |  - Search Discovery: Web & Social source runs      |
|  ( ) Search Discovery       |  - Hotels & Config: Geocode, rooms, dates, keywords|
|  ( ) Hotels & Config        |  - Billing & Plan: Usage quotas + Plan checkout    |
|  ( ) Billing & Plan         |  - Team & Invites: Invite Admin/Manager/Sales,     |
|  ( ) Team & Invites         |    view pending invites, update member role/status |
|  ( ) Website Tour           |                                                    |
+----------------------------------------------------------------------------------+
```

### 3. `ORG_ADMIN` — Organization Admin
Identical operational screens as `ORG_OWNER`, **without `Billing & Plan`** and without permission to invite/promote another `ORG_OWNER`.

### 4. `HOTEL_MANAGER` — Hotel Manager
Property, discovery, assignment, and export operations (`Overview`, `Qualified Leads` with **Assign Lead** & **Export `.xlsx`**, `CRM Performance`, `Search Discovery`, `Hotels & Config`, `Website Tour`) — **without `Billing & Plan` or `Team & Invites`**.

### 5. `HOTEL_SALES_EXEC` — Hotel Sales Executive (`sales@nexushospitality.demo`)
Focused outbound sales workspace without configuration, search triggering, team management, billing, lead assignment, or Excel exports:

```text
+----------------------------------------------------------------------------------+
| SIDEBAR                     |  Logged in as: Hotel Sales Executive (HOTEL_SALES_EXEC)
|-----------------------------|----------------------------------------------------|
| Neha Sharma                 |  Focused Outbound Sales Workspace:                 |
| Org: [Nexus Hospitality v]  |  - Overview: Read lead & booking summary KPIs      |
| Navigation:                 |  - Qualified Leads: Filter + Inspect Score/Route/  |
|  (*) Overview               |    Overnight Evidence + Verified Phone/WhatsApp/   |
|  ( ) Qualified Leads        |    Email/Social URL + Update CRM Status & INR Value|
|  ( ) CRM Performance        |    + Log Call/WhatsApp/Email Activity              |
|  ( ) Website Tour           |  - CRM Performance: Sales conversion metrics       |
+----------------------------------------------------------------------------------+
```

