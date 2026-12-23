# SkillNexus – Career & Skill Development Platform

SkillNexus is a Flask web application that helps students compare their current skills with the skills required for a chosen career, identify gaps and plan what to learn next.

**Status:** Under development. Deployment is pending.

## Features

Implemented:

- **Authentication:** user registration, login and logout with hashed passwords and session-based access.
- **Profile management:** create and edit a profile with college, degree, graduation year and interests.
- **Skill management:** add, update and delete skills with a 1–5 proficiency level.
- **Career exploration:** browse careers, view the skills each one requires, and select a target career.
- **Skill gap analysis:** compares your skill levels with a career's required levels and calculates a readiness score.
- **Job match:** shows the percentage of the target career's required skills that you already meet.
- **Learning roadmap:** lists the skills to improve for the selected career.
- **Progress tracking:** records readiness over time.
- **Resume analyzer:** upload a PDF resume and check which of the target career's required skills appear in it (keyword matching).
- **Career advisor:** a rule-based assistant that answers common questions about your gaps and readiness using your stored data. It does not use machine learning or an LLM.

Planned:

- Evidence and certificate management
- Skill graph visualization
- Settings page
- Career recommendations and learning resources

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Database | MySQL (MySQL-compatible databases such as TiDB should also work) |
| Frontend | HTML5, CSS3, JavaScript |
| PDF parsing | pypdf |
| Version control | Git, GitHub |

## Database

The schema is in `database/schema.sql` and creates 11 tables: `users`, `profiles`, `skills`, `user_skills`, `careers`, `career_skills`, `roadmaps`, `progress`, `job_matches`, `evidence` and `skill_evidence`. The `job_matches`, `evidence` and `skill_evidence` tables are reserved for planned features.

## Getting Started

### Prerequisites

- Python 3
- A MySQL-compatible database server
- Git

### Setup

1. Clone the repository:

   ```bash
   git clone https://github.com/dynob-ops/SkillNexus.git
   cd SkillNexus
   ```

2. Create and activate a virtual environment:

   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Create a `.env` file in the project root:

   ```text
   DB_HOST=your-database-host
   DB_USER=your-database-user
   DB_PASSWORD=your-database-password
   DB_NAME=skillnexus
   DB_PORT=3306
   ```

   `.env` is listed in `.gitignore`. Never commit credentials.

5. Create the tables by running `database/schema.sql` against your database.

6. Load the career and skill-requirement data the app needs (`database/seed.sql`).

7. Run the application:

   ```bash
   python app.py
   ```

   Open `http://127.0.0.1:5000/` in your browser.

## Project Structure

```text
SkillNexus/
├── app.py
├── database.py
├── requirements.txt
├── database/
│   └── schema.sql
├── static/
│   ├── css/
│   └── js/
└── templates/
```

## Security

- Passwords are hashed with Werkzeug before storage.
- Pages that hold user data require a logged-in session.
- Database queries use parameterized statements.

## Author

Developed by **Prathamesh Bhosale**, B.Sc. Computer Science student, SPPU.
[LinkedIn](https://www.linkedin.com/in/prathamesh-bhosale-591064362)
