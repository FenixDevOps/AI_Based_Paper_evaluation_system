# GradeLens — Frontend (Phase 4)

React.js + Vite + Tailwind CSS educational SaaS frontend for the **AI-Based Intelligent Answer Sheet Evaluation System**.

> **Status Notice:** Phase 4 runs in **Frontend Demonstration Mode** backed by browser `localStorage`. No backend API, database, or production authentication server is connected yet. Demo evaluation scores and feedback mirror the real Phase 1/2 Python schema (`evaluation/evaluation_engine.py`) and are clearly labelled as **Demo Data** across the UI.

## Tech Stack

- **React 19** (functional components & Hooks)
- **Vite 8** (dev server & production bundler)
- **Tailwind CSS 3.4** (consistent design-system tokens)
- **React Router DOM 7** (role-protected Teacher & Student routes)
- **Axios** (configured API client in `src/services/api.js`, ready for Phase 5 backend)
- **Recharts** (responsive analytical visualizations)
- **Lucide React** (clean stroke icon system)

## Colour System

| Token | Hex |
|---|---|
| Primary Navy | `#0B1F3A` |
| Secondary Navy | `#142D4E` |
| Primary Blue | `#2563EB` |
| Light Blue | `#EFF6FF` |
| Background | `#F8FAFC` |
| White Surface | `#FFFFFF` |
| Main Text | `#1E293B` |
| Secondary Text | `#64748B` |
| Border | `#E2E8F0` |
| Success | `#16A34A` |
| Warning | `#D97706` |
| Error | `#DC2626` |

## Setup & Commands

```powershell
cd frontend
npm install

# Start development server (http://localhost:5173)
npm run dev

# Build production bundle
npm run build

# Preview production build
npm run preview
```

## Demo Credentials (Frontend Local Only)

| Role | Email | Password |
|---|---|---|
| Teacher | `kavitha.nair@college.edu` | `Password@123` |
| Student | `aarav.sharma@college.edu` | `Password@123` |

## Folder Structure

```text
frontend/
├── index.html
├── tailwind.config.js
├── postcss.config.js
├── vite.config.js
├── package.json
└── src/
    ├── components/
    │   ├── common/index.jsx        # Reusable UI primitives
    │   └── layout/                 # Sidebar & Header
    ├── context/AppContext.jsx      # LocalStorage-backed demo state & CRUD
    ├── data/mockData.js            # Sample CSE exams, rubrics, & demo evaluations
    ├── layouts/AppLayout.jsx       # Responsive authenticated shell
    ├── pages/
    │   ├── auth/                   # LoginPage, RegisterPage
    │   ├── teacher/                # TeacherDashboard, QuestionManagementPage, AnalyticsPage
    │   ├── student/                # StudentDashboard, UploadAnswerSheetPage
    │   └── shared/                 # ExaminationsPage, EvaluationPage, ResultsPage, ProfilePage
    ├── routes/ProtectedRoute.jsx   # Role-aware route guards
    ├── services/api.js             # Axios client prepared for future backend
    ├── utils/formatters.js         # Marks/grade/percentage/file/date helpers
    ├── App.jsx
    ├── main.jsx
    └── index.css
```

## Implemented Pages & Workflows

- **Auth:** Login (role toggle, password visibility, remember me, forgot password dialog), Registration (full validation, role & institution selection).
- **Teacher Portal:** Dashboard (KPIs, recent submissions, manual-review alerts, quick actions, subject chart), Examinations (create/edit/filter/details), Question Bank (add/edit/delete with confirmation, rubric sum validation, automatic total marks), AI Evaluation Review (side-by-side answers, editable bounded marks, feedback, keyword evidence, draft/approve/manual-review actions), Results Ledger (breakdown modal, CSV & TXT export), Analytics (4 Recharts charts).
- **Student Portal:** Distinct Student Dashboard (welcome banner, open/upcoming schedule, compact status strip, score trend chart, recent results), Examinations browser, Upload Answer Sheet (drag-and-drop, PDF/JPG/PNG + 15 MB validation, progress bar, confirmation), My Evaluations (read-only marks & feedback), My Results (breakdown & downloadable sheet).
- **Shared:** Editable Account Profile, collapsible desktop sidebar, mobile slide-over drawer, interactive notifications popover, toast feedback.
