"""JSON API. Run with: flask --app afsphere.FlaskApp run."""

import os
import mimetypes
from io import BytesIO
from werkzeug.utils import secure_filename

import flask
from werkzeug.exceptions import BadRequest, HTTPException

from .AfsphereDB import AfsphereDB

app = flask.Flask(__name__)
app.config["DATABASE_URL"] = os.environ.get("DATABASE_URL", "")
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"


accesses: dict[str, int] = {}
blacklist: set[str] = set()
access_limit = 25


@app.before_request
def check_auth():
    if flask.request.endpoint == "static":
        return
    remote_addr = flask.request.headers.get("X-Real-IP") or flask.request.remote_addr
    if remote_addr in blacklist:
        return flask.jsonify(error="blocked"), 401

    login_session = flask.request.cookies.get("login_key")
    authenticated = False
    if login_session:
        flask.g.db = AfsphereDB(app.config["DATABASE_URL"])
        authenticated = flask.g.db.check_login_session(login_session)

    if not authenticated:
        accesses[remote_addr] = accesses.get(remote_addr, 0) + 1
        if accesses[remote_addr] >= access_limit:
            blacklist.add(remote_addr)
            return flask.jsonify(error="blocked"), 401

    if flask.request.endpoint is None:
        return
    if flask.request.endpoint not in ("login", "login_page") and not authenticated:
        return flask.redirect(flask.url_for("login_page"))
    if "db" not in flask.g:
        flask.g.db = AfsphereDB(app.config["DATABASE_URL"])


@app.after_request
def finish_transaction(response):
    db = flask.g.get("db")
    if db is not None:
        if response.status_code < 400:
            db.commit()
        else:
            db.rollback()
    return response


@app.teardown_appcontext
def close_db(error):
    db = flask.g.pop("db", None)
    if db is not None:
        db.close()


@app.errorhandler(HTTPException)
def http_error(error):
    response = error.get_response()
    response.data = app.json.dumps({"error": error.description})
    response.content_type = "application/json"
    return response


def json_body() -> dict:
    data = flask.request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadRequest("Expected a JSON object")
    return data


def filters(name: str) -> list[str]:
    return list(dict.fromkeys(flask.request.args.get(name, "").split()))


def pagination() -> tuple[int, int]:
    try:
        page = int(flask.request.args.get("page", "0"))
        size = int(flask.request.args.get("page_size", "32"))
    except ValueError:
        raise BadRequest("page and page_size must be integers") from None
    if page < 0 or not 1 <= size <= 100:
        raise BadRequest("page must be >= 0 and page_size between 1 and 100")
    return page, size


@app.route("/api/login", methods=["POST"])
def login():
    data = json_body()
    username = data.get("username") or data.get("user")
    password = data.get("password")
    if not isinstance(username, str) or not username.strip() or not isinstance(password, str) or not password:
        raise BadRequest("username and password are required strings")
    token = flask.g.db.login_user(username, password)
    if token is None:
        return flask.jsonify(error="invalid credentials"), 401
    response = flask.jsonify(session_token=token)
    response.set_cookie(
        "login_key", token, max_age=7 * 24 * 60 * 60,
        httponly=True, samesite="Lax",
        secure=app.config["SESSION_COOKIE_SECURE"],
    )
    return response


@app.route("/")
def home():
    return flask.render_template("home.html")


@app.route("/login")
def login_page():
    return flask.render_template("login.html")


@app.route("/questions/new")
def create_question_page():
    return flask.render_template("create_question.html")


@app.route("/questions")
def search_questions_page():
    return flask.render_template("search_questions.html")


@app.route("/api/question", methods=["POST"])
def add_question():
    data = json_body()
    question = data.get("question")
    if not isinstance(question, str) or not question.strip():
        raise BadRequest("Enter a question.")
    tags = data.get("tags", [])
    if not isinstance(tags, list) or any(
        not isinstance(value, str) or not value.strip() or
        any(char.isspace() for char in value.strip()) for value in tags
    ):
        raise BadRequest("Collections must be a list of names without spaces.")
    tags = list(dict.fromkeys(tag.strip().lower() for tag in tags))
    row = flask.g.db.insert_question(question_content=question.strip(), tags=tags)
    return flask.jsonify(question_id=row["question_id"]), 201


@app.route("/api/search_questions_paginated", methods=["GET"])
def search_questions_paginated():
    tags = filters("tags")
    page, page_size = pagination()
    result = flask.g.db.search_questions_by_tags_paginated(tags, page, page_size)
    return flask.jsonify(result)


@app.route("/api/search_questions_all", methods=["GET"])
def search_questions_all():
    tags = filters("tags")
    result = flask.g.db.search_questions_by_tags_all(tags)
    return flask.jsonify(result)


@app.route("/api/search_files_paginated", methods=["GET"])
def search_files_paginated():
    tags = filters("tags")
    page, page_size = pagination()
    result = flask.g.db.search_files_by_tags_paginated(tags, page, page_size)
    return flask.jsonify(result)


@app.route("/api/search_files_all", methods=["GET"])
def search_files_all():
    tags = filters("tags")
    result = flask.g.db.search_files_by_tags_all(tags)
    return flask.jsonify(result)


@app.route("/questions/<int:question_id>")
def question_page(question_id):
    question = flask.g.db.get_question(question_id)
    if question is None:
        flask.abort(404, description="Question not found.")
    answers = flask.g.db.get_question_answers(question_id)
    return flask.render_template("question.html", question=question, answers=answers)


@app.route("/questions/<int:question_id>/answers/new")
def create_answer_page(question_id):
    question = flask.g.db.get_question(question_id)
    if question is None:
        flask.abort(404, description="Question not found.")
    return flask.render_template("create_answer.html", question=question)


@app.route("/api/questions/<int:question_id>/answers", methods=["POST"])
def add_answer(question_id):
    content = json_body().get("answer")
    if not isinstance(content, str) or not content.strip():
        raise BadRequest("Enter an answer.")
    db = flask.g.db
    if db.get_question(question_id) is None:
        flask.abort(404, description="Question not found.")
    user = db.get_username_session(flask.request.cookies.get("login_key"))
    if user is None:
        return flask.redirect(flask.url_for("login_page"))
    answer = db.insert_answer(question_id, content.strip(), user_id=user["user_id"])
    return flask.jsonify(answer_id=answer["answer_id"]), 201


@app.route("/answers/<int:answer_id>")
def answer_page(answer_id):
    answer = flask.g.db.get_answer(answer_id)
    if answer is None:
        flask.abort(404, description="Answer not found.")
    question = flask.g.db.get_question(answer["question_id"])
    if question is None:
        flask.abort(404, description="Question not found.")
    return flask.render_template("answer.html", question=question, answer=answer)



@app.route("/api/files", methods=["POST"])
def upload_file():
    upload = flask.request.files.get("file")
    if upload is None or not upload.filename:
        raise BadRequest("Choose a file.")
    name = secure_filename(upload.filename)
    if not name:
        raise BadRequest("Invalid file name.")
    tags = flask.request.form.get("tags", "").lower().split()
    row = flask.g.db.insert_file_content(name, upload.read(), tags=tags)
    return flask.jsonify(file_id=row["file_id"], file_name=row["file_name"]), 201


def file_media_type(name):
    media_type = mimetypes.guess_type(name or "")[0] or "application/octet-stream"
    # Only passive media types are displayed inline.
    allowed = {"application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp",
               "image/avif", "image/bmp", "video/mp4", "video/webm", "video/ogg",
               "audio/mpeg", "audio/mp4", "audio/ogg", "audio/wav", "audio/x-wav",
               "audio/webm", "audio/flac"}
    return media_type if media_type in allowed else "application/octet-stream"


@app.route("/api/files/<int:file_id>/content")
def file_content(file_id):
    file = flask.g.db.get_file(file_id)
    if file is None or file["file_content"] is None:
        flask.abort(404, description="File not found.")
    media_type = file_media_type(file["file_name"])
    content = flask.g.db.read_oid(file["file_content"])
    response = flask.send_file(
        BytesIO(content), mimetype=media_type,
        download_name=file["file_name"] or "download",
        as_attachment=flask.request.args.get("download") == "1" or media_type == "application/octet-stream",
        conditional=True, max_age=0,
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "sandbox"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/files/new")
def upload_file_page():
    return flask.render_template("upload_file.html")


@app.route("/files")
def files_page():
    return flask.render_template("files.html")


@app.route("/files/<int:file_id>")
def file_page(file_id):
    file = flask.g.db.get_file(file_id)
    if file is None:
        flask.abort(404, description="File not found.")
    return flask.render_template("file.html", file=file, media_type=file_media_type(file["file_name"]))



LABEL_TITLES = {"file-tags": "File tags", "question-collections": "Question collections"}


@app.route("/api/labels/<kind>", methods=["GET", "POST"])
def labels_api(kind):
    if kind not in LABEL_TITLES:
        flask.abort(404)
    if flask.request.method == "GET":
        return flask.jsonify(flask.g.db.search_labels(kind, flask.request.args.get("name", "")))
    data = json_body()
    name = data.get("tag_name")
    content = data.get("tag_content", "")
    if not isinstance(name, str) or not name.strip() or any(c.isspace() for c in name.strip()):
        raise BadRequest("Enter a name without spaces.")
    if not isinstance(content, str):
        raise BadRequest("Content must be text.")
    return flask.jsonify(flask.g.db.save_label(kind, name.strip().lower(), content)), 201


@app.route("/labels/<kind>")
@app.route("/labels/<kind>/new")
def labels_page(kind):
    if kind not in LABEL_TITLES:
        flask.abort(404)
    return flask.render_template("labels.html", kind=kind, title=LABEL_TITLES[kind],
                                 creating=flask.request.path.endswith("/new"))
