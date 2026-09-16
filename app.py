import os

from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection
import MySQLdb
from flask_mysqldb import MySQL
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

app.secret_key = "skillnexus-secret-key"

app.config["MYSQL_HOST"] = "localhost"
app.config["MYSQL_USER"] = "root"
app.config["MYSQL_PASSWORD"] = os.getenv("MYSQL_PASSWORD")
app.config["MYSQL_DB"] = "skillnexus"
app.config["MYSQL_CURSORCLASS"] = "DictCursor"

mysql = MySQL(app)

@app.route("/")
def home():

    career = None
    home_skills = []
    readiness_score = 0
    careers = []

    if "user_id" in session:

        user_id = session["user_id"]

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Get all careers for the career selector
        cursor.execute(
            """
            SELECT id, career_name, description
            FROM careers
            ORDER BY career_name
            """
        )

        careers = cursor.fetchall()

        # Get user's selected career
        cursor.execute(
            """
            SELECT target_career_id
            FROM profiles
            WHERE user_id = %s
            """,
            (user_id,)
        )

        profile = cursor.fetchone()

        if profile and profile.get("target_career_id"):

            target_career_id = profile["target_career_id"]

            # Get selected career
            cursor.execute(
                """
                SELECT id, career_name, description
                FROM careers
                WHERE id = %s
                """,
                (target_career_id,)
            )

            career = cursor.fetchone()

            if career:

                # Get required skills and user's current levels
                cursor.execute(
                    """
                    SELECT
                        skills.id,
                        skills.skill_name,
                        skills.category,
                        career_skills.required_level,
                        career_skills.importance,
                        COALESCE(user_skills.proficiency, 0) AS user_level
                    FROM career_skills
                    JOIN skills
                        ON career_skills.skill_id = skills.id
                    LEFT JOIN user_skills
                        ON user_skills.skill_id = skills.id
                        AND user_skills.user_id = %s
                    WHERE career_skills.career_id = %s
                    ORDER BY career_skills.importance DESC,
                             skills.skill_name
                    """,
                    (user_id, target_career_id)
                )

                skills = cursor.fetchall()

                total_required = 0
                total_user = 0

                for skill in skills:

                    user_level = int(skill["user_level"] or 0)
                    required_level = int(
                        skill["required_level"] or 1
                    )

                    if required_level <= 0:
                        required_level = 1

                    user_percent = round(
                        min(
                            (user_level / required_level) * 100,
                            100
                        )
                    )

                    required_percent = 100

                    skill["user_percent"] = user_percent
                    skill["required_percent"] = required_percent

                    total_required += required_level

                    total_user += min(
                        user_level,
                        required_level
                    )

                    home_skills.append(skill)

                # Calculate career readiness
                if total_required > 0:

                    readiness_score = round(
                        (total_user / total_required) * 100
                    )

        cursor.close()
        connection.close()

    return render_template(
        "index.html",
        career=career,
        careers=careers,
        home_skills=home_skills,
        readiness_score=readiness_score
    )

@app.route("/set-career", methods=["POST"])
def set_career():

    if "user_id" not in session:
        return redirect(url_for("login"))

    career_id = request.form.get("career_id")

    if not career_id:
        return redirect(url_for("home"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Check whether the career exists
    cursor.execute(
        """
        SELECT id
        FROM careers
        WHERE id = %s
        """,
        (career_id,)
    )

    career = cursor.fetchone()

    if not career:
        cursor.close()
        connection.close()
        return redirect(url_for("home"))

    # Check whether profile already exists
    cursor.execute(
        """
        SELECT id
        FROM profiles
        WHERE user_id = %s
        """,
        (session["user_id"],)
    )

    profile = cursor.fetchone()

    if profile:

        cursor.execute(
            """
            UPDATE profiles
            SET target_career_id = %s
            WHERE user_id = %s
            """,
            (
                career_id,
                session["user_id"]
            )
        )

    else:

        cursor.execute(
            """
            INSERT INTO profiles
            (user_id, target_career_id)
            VALUES (%s, %s)
            """,
            (
                session["user_id"],
                career_id
            )
        )

    connection.commit()

    cursor.close()
    connection.close()

    return redirect(url_for("home"))


@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            return "Passwords do not match."

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        cursor = connection.cursor()

        try:

            cursor.execute(
                """
                INSERT INTO users (name, email, password)
                VALUES (%s, %s, %s)
                """,
                (name, email, hashed_password)
            )

            connection.commit()

        except Exception as e:

            connection.rollback()
            cursor.close()
            connection.close()

            return "Registration failed: " + str(e)

        cursor.close()
        connection.close()

        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            """
            SELECT id, name, email, password
            FROM users
            WHERE email = %s
            """,
            (email,)
        )

        user = cursor.fetchone()

        cursor.close()
        connection.close()

        if user is None:
            return "No account found with this email."

        if not check_password_hash(user["password"], password):
            return "Incorrect password."

        session["user_id"] = user["id"]
        session["user_name"] = user["name"]

        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    user_id = session["user_id"]

    # Count user's skills
    cursor.execute(
        """
        SELECT COUNT(*) AS total
        FROM user_skills
        WHERE user_id = %s
        """,
        (user_id,)
    )

    skills_count = cursor.fetchone()["total"]

    # Get user's target career
    cursor.execute(
        """
        SELECT
            careers.id AS career_id,
            careers.career_name
        FROM profiles
        JOIN careers
            ON profiles.target_career_id = careers.id
        WHERE profiles.user_id = %s
        """,
        (user_id,)
    )

    career = cursor.fetchone()

    readiness_score = 0
    skill_gaps_count = 0

    career_skills = []

    # Chart data
    category_data = {}

    if career:

        # Get career requirements and user's skill levels
        cursor.execute(
            """
            SELECT
                skills.skill_name,
                skills.category,
                career_skills.required_level,
                career_skills.importance,
                COALESCE(user_skills.proficiency, 0) AS user_level
            FROM career_skills
            JOIN skills
                ON career_skills.skill_id = skills.id
            LEFT JOIN user_skills
                ON user_skills.skill_id = skills.id
                AND user_skills.user_id = %s
            WHERE career_skills.career_id = %s
            ORDER BY career_skills.importance DESC
            """,
            (
                user_id,
                career["career_id"]
            )
        )

        career_skills = cursor.fetchall()

        total_required = 0
        total_user = 0

        for skill in career_skills:

            user_level = skill["user_level"]
            required_level = skill["required_level"]

            # Count skill gaps
            if user_level < required_level:
                skill_gaps_count += 1

            # Readiness calculation
            total_required += required_level

            total_user += min(
                user_level,
                required_level
            )

            # Category data for chart
            category = skill["category"]

            if not category:
                category = "Other"

            if category not in category_data:
                category_data[category] = {
                    "user_total": 0,
                    "required_total": 0,
                    "count": 0
                }

            category_data[category]["user_total"] += user_level
            category_data[category]["required_total"] += required_level
            category_data[category]["count"] += 1

        # Calculate career readiness
        if total_required > 0:

            readiness_score = round(
                (total_user / total_required) * 100,
                2
            )

    # Get user's skills
    cursor.execute(
        """
        SELECT
            skills.skill_name,
            skills.category,
            user_skills.proficiency
        FROM user_skills
        JOIN skills
            ON user_skills.skill_id = skills.id
        WHERE user_skills.user_id = %s
        ORDER BY skills.skill_name
        """,
        (user_id,)
    )

    user_skills = cursor.fetchall()

    # Prepare chart data
    chart_categories = []
    chart_user_levels = []
    chart_required_levels = []

    for category, values in category_data.items():

        chart_categories.append(category)

        average_user = (
            values["user_total"] / values["count"]
        )

        average_required = (
            values["required_total"] / values["count"]
        )

        chart_user_levels.append(
            round(average_user, 2)
        )

        chart_required_levels.append(
            round(average_required, 2)
        )

    cursor.close()
    connection.close()

    return render_template(
        "dashboard.html",

        career=career,

        user_skills=user_skills,

        career_skills=career_skills,

        skills_count=skills_count,

        readiness_score=readiness_score,

        skill_gaps_count=skill_gaps_count,

        chart_categories=chart_categories,

        chart_user_levels=chart_user_levels,

        chart_required_levels=chart_required_levels
    )


# ---------------- SKILLS ----------------

@app.route("/skills", methods=["GET", "POST"])
def skills():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":

        skill_name = request.form["skill_name"].strip()
        category = request.form["category"]
        proficiency = request.form["proficiency"]

        cursor.execute(
            """
            SELECT id
            FROM skills
            WHERE skill_name = %s
            """,
            (skill_name,)
        )

        skill = cursor.fetchone()

        if skill:

            skill_id = skill["id"]

        else:

            cursor.execute(
                """
                INSERT INTO skills
                (skill_name, category)
                VALUES (%s, %s)
                """,
                (
                    skill_name,
                    category
                )
            )

            skill_id = cursor.lastrowid

        cursor.execute(
            """
            SELECT id
            FROM user_skills
            WHERE user_id = %s
              AND skill_id = %s
            """,
            (
                session["user_id"],
                skill_id
            )
        )

        existing_skill = cursor.fetchone()

        if existing_skill:

            cursor.execute(
                """
                UPDATE user_skills
                SET proficiency = %s
                WHERE user_id = %s
                  AND skill_id = %s
                """,
                (
                    proficiency,
                    session["user_id"],
                    skill_id
                )
            )

        else:

            cursor.execute(
                """
                INSERT INTO user_skills
                (user_id, skill_id, proficiency)
                VALUES (%s, %s, %s)
                """,
                (
                    session["user_id"],
                    skill_id,
                    proficiency
                )
            )

        connection.commit()

    cursor.execute(
        """
        SELECT
            skills.id AS skill_id,
            skills.skill_name,
            skills.category,
            user_skills.proficiency
        FROM user_skills
        JOIN skills
            ON user_skills.skill_id = skills.id
        WHERE user_skills.user_id = %s
        ORDER BY skills.skill_name
        """,
        (session["user_id"],)
    )

    user_skills = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "skills.html",
        user_skills=user_skills
    )

@app.route("/profile")
def profile():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT
            users.name,
            users.email,
            profiles.college,
            profiles.degree,
            profiles.graduation_year,
            profiles.interests,
            profiles.target_career_id,
            careers.career_name
        FROM users
        LEFT JOIN profiles
            ON users.id = profiles.user_id
        LEFT JOIN careers
            ON profiles.target_career_id = careers.id
        WHERE users.id = %s
        """,
        (session["user_id"],)
    )

    profile_data = cursor.fetchone()

    cursor.close()
    connection.close()

    return render_template(
        "profile.html",
        profile=profile_data
    )

@app.route("/edit-profile", methods=["GET", "POST"])
def edit_profile():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    user_id = session["user_id"]

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        college = request.form.get("college", "").strip()
        degree = request.form.get("degree", "").strip()
        graduation_year = request.form.get("graduation_year", "").strip()
        interests = request.form.get("interests", "").strip()

        if not name:
            return "Name is required."

        if graduation_year:
            graduation_year = int(graduation_year)
        else:
            graduation_year = None

        cursor.execute(
            """
            UPDATE users
            SET name = %s
            WHERE id = %s
            """,
            (name, user_id)
        )

        cursor.execute(
            """
            SELECT id
            FROM profiles
            WHERE user_id = %s
            """,
            (user_id,)
        )

        existing_profile = cursor.fetchone()

        if existing_profile:

            cursor.execute(
                """
                UPDATE profiles
                SET
                    college = %s,
                    degree = %s,
                    graduation_year = %s,
                    interests = %s
                WHERE user_id = %s
                """,
                (
                    college,
                    degree,
                    graduation_year,
                    interests,
                    user_id
                )
            )

        else:

            cursor.execute(
                """
                INSERT INTO profiles
                (
                    user_id,
                    college,
                    degree,
                    graduation_year,
                    interests
                )
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    college,
                    degree,
                    graduation_year,
                    interests
                )
            )

        connection.commit()

        session["user_name"] = name

        cursor.close()
        connection.close()

        return redirect(url_for("profile"))

    cursor.execute(
        """
        SELECT
            users.name,
            users.email,
            profiles.college,
            profiles.degree,
            profiles.graduation_year,
            profiles.interests
        FROM users
        LEFT JOIN profiles
            ON users.id = profiles.user_id
        WHERE users.id = %s
        """,
        (user_id,)
    )

    profile = cursor.fetchone()

    cursor.close()
    connection.close()

    return render_template(
        "edit_profile.html",
        profile=profile
    )


@app.route("/delete-skill/<int:skill_id>")
def delete_skill(skill_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        """
        DELETE FROM user_skills
        WHERE user_id = %s
          AND skill_id = %s
        """,
        (
            session["user_id"],
            skill_id
        )
    )

    connection.commit()

    cursor.close()
    connection.close()

    return redirect(url_for("skills"))


# ---------------- CAREERS ----------------

@app.route("/careers")
def careers():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT id, career_name, description
        FROM careers
        ORDER BY career_name
        """
    )

    careers = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "careers.html",
        careers=careers
    )


@app.route("/career/<int:career_id>")
def career_details(career_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT id, career_name, description
        FROM careers
        WHERE id = %s
        """,
        (career_id,)
    )

    career = cursor.fetchone()

    if career is None:

        cursor.close()
        connection.close()

        return "Career not found."

    cursor.execute(
        """
        SELECT
            skills.skill_name,
            skills.category,
            career_skills.required_level
        FROM career_skills
        JOIN skills
            ON career_skills.skill_id = skills.id
        WHERE career_skills.career_id = %s
        ORDER BY career_skills.importance DESC
        """,
        (career_id,)
    )

    career_skills = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "career_details.html",
        career=career,
        career_skills=career_skills
    )


# ---------------- SKILL GAP ----------------

@app.route("/skill-gap/<int:career_id>")
def skill_gap(career_id):

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT id, career_name, description
        FROM careers
        WHERE id = %s
        """,
        (career_id,)
    )

    career = cursor.fetchone()

    if career is None:

        cursor.close()
        connection.close()

        return "Career not found."

    cursor.execute(
        """
        SELECT
            skills.id AS skill_id,
            skills.skill_name,
            skills.category,
            career_skills.required_level,
            COALESCE(user_skills.proficiency, 0) AS user_level
        FROM career_skills
        JOIN skills
            ON career_skills.skill_id = skills.id
        LEFT JOIN user_skills
            ON user_skills.skill_id = skills.id
            AND user_skills.user_id = %s
        WHERE career_skills.career_id = %s
        ORDER BY career_skills.importance DESC
        """,
        (
            session["user_id"],
            career_id
        )
    )

    skill_gap = cursor.fetchall()

    total_required = 0
    total_user = 0

    for skill in skill_gap:

        skill["gap"] = max(
            skill["required_level"] - skill["user_level"],
            0
        )

        total_required += skill["required_level"]

        total_user += min(
            skill["user_level"],
            skill["required_level"]
        )

    if total_required > 0:

        readiness_score = round(
            (total_user / total_required) * 100,
            2
        )

    else:

        readiness_score = 0

    cursor.close()
    connection.close()

    return render_template(
        "skill_gap.html",
        career=career,
        skill_gap=skill_gap,
        readiness_score=readiness_score
    )


# ---------------- ROADMAP ----------------

@app.route("/roadmap")
def roadmap():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT
            careers.id AS career_id,
            careers.career_name
        FROM profiles
        JOIN careers
            ON profiles.target_career_id = careers.id
        WHERE profiles.user_id = %s
        """,
        (session["user_id"],)
    )

    career = cursor.fetchone()

    roadmap_skills = []

    if career:

        cursor.execute(
            """
            SELECT
                skills.skill_name,
                skills.category,
                career_skills.required_level,
                COALESCE(user_skills.proficiency, 0) AS user_level
            FROM career_skills
            JOIN skills
                ON career_skills.skill_id = skills.id
            LEFT JOIN user_skills
                ON user_skills.skill_id = skills.id
                AND user_skills.user_id = %s
            WHERE career_skills.career_id = %s
            ORDER BY career_skills.importance DESC
            """,
            (
                session["user_id"],
                career["career_id"]
            )
        )

        roadmap_skills = cursor.fetchall()

        for skill in roadmap_skills:

            skill["gap"] = max(
                skill["required_level"] - skill["user_level"],
                0
            )

    cursor.close()
    connection.close()

    return render_template(
        "roadmap.html",
        career=career,
        roadmap_skills=roadmap_skills
    )


# ---------------- PROGRESS ----------------

@app.route("/progress")
def progress():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    user_id = session["user_id"]

    readiness_score = 0
    completed_skills = 0
    total_skills = 0

    progress_skills = []
    progress_history = []

    skill_names = []
    user_levels = []
    required_levels = []

    history_dates = []
    history_scores = []

    # Get target career

    cursor.execute(
        """
        SELECT
            careers.id AS career_id,
            careers.career_name
        FROM profiles
        JOIN careers
            ON profiles.target_career_id = careers.id
        WHERE profiles.user_id = %s
        """,
        (user_id,)
    )

    career = cursor.fetchone()

    if career:

        # Get career requirements

        cursor.execute(
            """
            SELECT
                skills.skill_name,
                skills.category,
                career_skills.required_level,
                COALESCE(user_skills.proficiency, 0) AS user_level
            FROM career_skills
            JOIN skills
                ON career_skills.skill_id = skills.id
            LEFT JOIN user_skills
                ON career_skills.skill_id = user_skills.skill_id
                AND user_skills.user_id = %s
            WHERE career_skills.career_id = %s
            ORDER BY career_skills.importance DESC
            """,
            (
                user_id,
                career["career_id"]
            )
        )

        career_skills = cursor.fetchall()

        total_required = 0
        total_user = 0

        for skill in career_skills:

            user_level = skill["user_level"]
            required_level = skill["required_level"]

            gap = max(
                required_level - user_level,
                0
            )

            if user_level >= required_level:

                status = "Completed"
                completed_skills += 1

            elif user_level > 0:

                status = "Needs Improvement"

            else:

                status = "Not Started"

            progress_skills.append(
                {
                    "skill_name": skill["skill_name"],
                    "category": skill["category"],
                    "user_level": user_level,
                    "required_level": required_level,
                    "gap": gap,
                    "status": status
                }
            )

            total_required += required_level

            total_user += min(
                user_level,
                required_level
            )

            skill_names.append(skill["skill_name"])
            user_levels.append(user_level)
            required_levels.append(required_level)

        total_skills = len(career_skills)

        # Calculate readiness

        if total_required > 0:

            readiness_score = round(
                (total_user / total_required) * 100,
                2
            )

        # Get previous progress records

        cursor.execute(
            """
            SELECT
                readiness_score,
                recorded_at
            FROM progress
            WHERE user_id = %s
              AND career_id = %s
            ORDER BY recorded_at ASC
            """,
            (
                user_id,
                career["career_id"]
            )
        )

        progress_history = cursor.fetchall()

        for record in progress_history:

            history_dates.append(
                str(record["recorded_at"])
            )

            history_scores.append(
                float(record["readiness_score"])
            )

    cursor.close()
    connection.close()

    return render_template(
        "progress.html",
        career=career,
        readiness_score=readiness_score,
        completed_skills=completed_skills,
        total_skills=total_skills,
        progress_skills=progress_skills,
        progress_history=progress_history,
        skill_names=skill_names,
        user_levels=user_levels,
        required_levels=required_levels,
        history_dates=history_dates,
        history_scores=history_scores
    )


# ---------------- JOB MATCH ----------------

@app.route("/job-match")
def job_match():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT
            careers.id AS career_id,
            careers.career_name
        FROM profiles
        JOIN careers
            ON profiles.target_career_id = careers.id
        WHERE profiles.user_id = %s
        """,
        (session["user_id"],)
    )

    career = cursor.fetchone()

    matched_skills = []
    missing_skills = []

    match_score = 0
    total_skills = 0
    matched_count = 0

    if career:

        cursor.execute(
            """
            SELECT
                skills.skill_name,
                skills.category,
                career_skills.required_level,
                COALESCE(user_skills.proficiency, 0) AS user_level
            FROM career_skills
            JOIN skills
                ON career_skills.skill_id = skills.id
            LEFT JOIN user_skills
                ON user_skills.skill_id = skills.id
                AND user_skills.user_id = %s
            WHERE career_skills.career_id = %s
            ORDER BY career_skills.importance DESC
            """,
            (
                session["user_id"],
                career["career_id"]
            )
        )

        career_skills = cursor.fetchall()

        total_skills = len(career_skills)

        for skill in career_skills:

            if skill["user_level"] >= skill["required_level"]:

                matched_skills.append(skill)
                matched_count += 1

            else:

                skill["gap"] = max(
                    skill["required_level"] - skill["user_level"],
                    0
                )

                missing_skills.append(skill)

        if total_skills > 0:

            match_score = round(
                (matched_count / total_skills) * 100,
                2
            )

    cursor.close()
    connection.close()

    return render_template(
        "job_match.html",
        career=career,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        match_score=match_score,
        total_skills=total_skills,
        matched_count=matched_count
    )


# ---------------- RESUME ANALYZER ----------------

@app.route("/resume-analyzer", methods=["GET", "POST"])
def resume_analyzer():

    if "user_id" not in session:
        return redirect(url_for("login"))

    analysis = None
    error = None
    career = None

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT
            careers.id AS career_id,
            careers.career_name
        FROM profiles
        JOIN careers
            ON profiles.target_career_id = careers.id
        WHERE profiles.user_id = %s
        """,
        (session["user_id"],)
    )

    career = cursor.fetchone()

    if request.method == "POST":

        if "resume" not in request.files:

            error = "Please select a resume."

        else:

            resume = request.files["resume"]

            if resume.filename == "":

                error = "Please select a resume."

            elif not resume.filename.lower().endswith(".pdf"):

                error = "Please upload a PDF resume."

            else:

                try:

                    from pypdf import PdfReader

                    reader = PdfReader(resume)

                    resume_text = ""

                    for page in reader.pages:

                        text = page.extract_text()

                        if text:
                            resume_text += text.lower() + " "

                    if not resume_text.strip():

                        error = "Could not read text from this PDF."

                    else:

                        found_skills = []

                        if career:

                            cursor.execute(
                                """
                                SELECT
                                    skills.skill_name,
                                    skills.category,
                                    career_skills.required_level
                                FROM career_skills
                                JOIN skills
                                    ON career_skills.skill_id = skills.id
                                WHERE career_skills.career_id = %s
                                ORDER BY career_skills.importance DESC
                                """,
                                (career["career_id"],)
                            )

                            required_skills = cursor.fetchall()

                            for skill in required_skills:

                                skill_name = skill["skill_name"]

                                if skill_name.lower() in resume_text:

                                    found_skills.append(
                                        {
                                            "skill_name": skill_name,
                                            "category": skill["category"],
                                            "required_level": skill["required_level"],
                                            "status": "Found"
                                        }
                                    )

                                else:

                                    found_skills.append(
                                        {
                                            "skill_name": skill_name,
                                            "category": skill["category"],
                                            "required_level": skill["required_level"],
                                            "status": "Missing"
                                        }
                                    )

                        analysis = {
                            "filename": resume.filename,
                            "skills": found_skills
                        }

                except Exception:

                    error = "There was a problem reading the resume."

    cursor.close()
    connection.close()

    return render_template(
        "resume_analyzer.html",
        analysis=analysis,
        error=error,
        career=career
    )


# ---------------- AI ADVISOR ----------------

@app.route("/ai-advisor", methods=["GET", "POST"])
def ai_advisor():

    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    answer = None

    cursor.execute(
        """
        SELECT
            careers.id AS career_id,
            careers.career_name
        FROM profiles
        JOIN careers
            ON profiles.target_career_id = careers.id
        WHERE profiles.user_id = %s
        """,
        (session["user_id"],)
    )

    career = cursor.fetchone()

    user_skills = []
    skill_gaps = []
    top_gap = None

    if career:

        cursor.execute(
            """
            SELECT
                skills.skill_name,
                skills.category,
                user_skills.proficiency
            FROM user_skills
            JOIN skills
                ON user_skills.skill_id = skills.id
            WHERE user_skills.user_id = %s
            ORDER BY skills.skill_name
            """,
            (session["user_id"],)
        )

        user_skills = cursor.fetchall()

        cursor.execute(
            """
            SELECT
                skills.skill_name,
                skills.category,
                career_skills.required_level
            FROM career_skills
            JOIN skills
                ON career_skills.skill_id = skills.id
            WHERE career_skills.career_id = %s
            ORDER BY career_skills.importance DESC
            """,
            (career["career_id"],)
        )

        required_skills = cursor.fetchall()

        for required_skill in required_skills:

            user_level = 0

            for user_skill in user_skills:

                if user_skill["skill_name"].lower() == required_skill["skill_name"].lower():

                    user_level = user_skill["proficiency"]
                    break

            gap = max(
                required_skill["required_level"] - user_level,
                0
            )

            skill = {
                "skill_name": required_skill["skill_name"],
                "category": required_skill["category"],
                "required_level": required_skill["required_level"],
                "user_level": user_level,
                "gap": gap
            }

            skill_gaps.append(skill)

        for skill in skill_gaps:

            if skill["gap"] > 0:

                if top_gap is None:

                    top_gap = skill

                elif skill["gap"] > top_gap["gap"]:

                    top_gap = skill

        if request.method == "POST":

            question = request.form.get(
                "question",
                ""
            ).strip().lower()

            if not question:

                answer = "Please enter a question."

            elif "skill" in question and (
                "improve" in question
                or "learn" in question
                or "first" in question
            ):

                if top_gap:

                    answer = (
                        "You should focus on "
                        + top_gap["skill_name"]
                        + " first. Your current level is "
                        + str(top_gap["user_level"])
                        + "/5, while your target career requires "
                        + str(top_gap["required_level"])
                        + "/5."
                    )

                else:

                    answer = (
                        "Your current skills match the available "
                        "requirements for your target career."
                    )

            elif "missing" in question or "gap" in question:

                missing_skills = []

                for skill in skill_gaps:

                    if skill["gap"] > 0:

                        missing_skills.append(
                            skill["skill_name"]
                        )

                if missing_skills:

                    answer = (
                        "The main skills you need to improve are: "
                        + ", ".join(missing_skills)
                        + "."
                    )

                else:

                    answer = (
                        "You currently have no skill gaps "
                        "for the available career requirements."
                    )

            elif "career" in question:

                answer = (
                    "Your selected target career is "
                    + career["career_name"]
                    + ". Focus on the skills required for this "
                    "career and improve the areas where you have gaps."
                )

            elif "readiness" in question or "ready" in question:

                total_required = 0
                total_user = 0

                for skill in skill_gaps:

                    total_required += skill["required_level"]

                    total_user += min(
                        skill["user_level"],
                        skill["required_level"]
                    )

                if total_required > 0:

                    readiness = round(
                        (total_user / total_required) * 100,
                        2
                    )

                    answer = (
                        "Your current career readiness is approximately "
                        + str(readiness)
                        + "%. Keep improving the skills where you have gaps."
                    )

                else:

                    answer = (
                        "There are no career skill requirements available "
                        "to calculate your readiness."
                    )

            else:

                if top_gap:

                    answer = (
                        "For your "
                        + career["career_name"]
                        + " goal, I recommend focusing on "
                        + top_gap["skill_name"]
                        + " first because it has your largest skill gap."
                    )

                else:

                    answer = (
                        "Keep building your skills and maintain your "
                        "current progress towards "
                        + career["career_name"]
                        + "."
                    )

    cursor.close()
    connection.close()

    return render_template(
        "ai_advisor.html",
        career=career,
        user_skills=user_skills,
        skill_gaps=skill_gaps,
        top_gap=top_gap,
        answer=answer
    )


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":
    app.run(debug=True)