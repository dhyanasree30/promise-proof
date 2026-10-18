
import io
import os
import re
import logging
from difflib import SequenceMatcher

import pandas as pd
from docx import Document
from pypdf import PdfReader
from flask import Flask, render_template, request, redirect, url_for, flash
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get(
    "SECRET_KEY", "local-development-key-change-before-deployment"
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

ALLOWED_REVIEW_EXTENSIONS = {
    ".csv", ".xlsx", ".xls", ".txt", ".docx", ".pdf"
}
ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

# Local demonstration: keeps the latest report in server memory.
# Reports are reset when the Flask server restarts.
latest_report = None

similarity_model = None
model_attempted = False


# --------------------------------------------------
# REVIEW FILE EXTRACTION
# --------------------------------------------------

def extract_table_text(df):
    """Extract a review column, or use all columns if none is recognizable."""
    if df.empty:
        return ""

    review_names = {
        "review", "reviews", "customer review", "customer reviews",
        "comment", "comments", "feedback", "text", "content",
        "review text", "review_text", "body"
    }

    for column in df.columns:
        if str(column).strip().lower() in review_names:
            return "\n".join(
                df[column].dropna().astype(str).tolist()
            )

    # Unknown spreadsheet layout: include all non-empty cells.
    lines = []
    for row in df.itertuples(index=False, name=None):
        values = [str(value) for value in row if pd.notna(value)]
        if values:
            lines.append(" | ".join(values))

    return "\n".join(lines)


def extract_reviews(file):
    """Read supported review file formats without saving them permanently."""
    filename = secure_filename(file.filename or "")
    extension = os.path.splitext(filename)[1].lower()

    if extension not in ALLOWED_REVIEW_EXTENSIONS:
        raise ValueError(
            "Unsupported file type. Upload CSV, XLSX, XLS, TXT, DOCX or PDF."
        )

    raw = file.read()

    if not raw:
        raise ValueError("The uploaded file is empty.")

    if extension == ".csv":
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding="utf-8-sig")
        except UnicodeDecodeError:
            df = pd.read_csv(io.BytesIO(raw), encoding="cp1252")
        return extract_table_text(df)

    if extension in {".xlsx", ".xls"}:
        df = pd.read_excel(io.BytesIO(raw))
        return extract_table_text(df)

    if extension == ".txt":
        try:
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return raw.decode("cp1252")

    if extension == ".docx":
        doc = Document(io.BytesIO(raw))
        paragraphs = [
            paragraph.text.strip()
            for paragraph in doc.paragraphs
            if paragraph.text.strip()
        ]

        for table in doc.tables:
            for row in table.rows:
                cells = [
                    cell.text.strip()
                    for cell in row.cells
                    if cell.text.strip()
                ]
                if cells:
                    paragraphs.append(" | ".join(cells))

        return "\n".join(paragraphs)

    if extension == ".pdf":
        reader = PdfReader(io.BytesIO(raw))

        if reader.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")

        return "\n".join(
            page.extract_text() or "" for page in reader.pages
        )

    raise ValueError("Could not read this file format.")


# --------------------------------------------------
# TEXT ANALYSIS
# --------------------------------------------------

def get_similarity_model():
    global similarity_model, model_attempted

    if not model_attempted:
        model_attempted = True
        try:
            from sentence_transformers import SentenceTransformer

            similarity_model = SentenceTransformer(
                "sentence-transformers/all-MiniLM-L6-v2"
            )
        except Exception:
            app.logger.warning(
                "Sentence Transformers unavailable; using text similarity."
            )
            similarity_model = None

    return similarity_model


def split_claims(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [part.strip() for part in parts if len(part.strip()) >= 3]


def compare_texts(claim, evidence):
    model = get_similarity_model()

    if model is not None:
        try:
            embeddings = model.encode(
                [claim, evidence],
                normalize_embeddings=True
            )
            score = float(embeddings[0] @ embeddings[1])
            return round(max(0, min(100, score * 100)), 1)
        except Exception:
            app.logger.exception("Semantic similarity failed.")

    return round(
        SequenceMatcher(
            None, claim.lower(), evidence.lower()
        ).ratio() * 100,
        1
    )


def count_reviews(text):
    """Count non-empty review lines, or paragraphs when needed."""
    lines = [line.strip() for line in (text or "").splitlines()
             if line.strip()]
    return len(lines)


def analyze_claims(ad_text, product_text, reviews):
    claims = split_claims(ad_text)
    evidence = split_claims(product_text)

    if not claims and ad_text.strip():
        claims = [ad_text.strip()]

    findings = []

    for claim in claims[:20]:
        if not evidence:
            findings.append({
                "claim": claim,
                "score": 0,
                "status": "Insufficient evidence",
                "detail": (
                    "Add product-page information to compare this claim."
                ),
                "evidence": ""
            })
            continue

        comparisons = [
            (compare_texts(claim, item), item)
            for item in evidence
        ]
        best_score, best_match = max(
            comparisons, key=lambda item: item[0]
        )

        if best_score >= 75:
            status = "Strong text similarity"
            detail = (
                "A similar statement appears in the supplied product information."
            )
        elif best_score >= 45:
            status = "Partial similarity"
            detail = (
                "The closest statement may discuss a related topic. "
                "Review it manually."
            )
        else:
            status = "Needs review"
            detail = (
                "No closely matching statement was found in the supplied text."
            )

        findings.append({
            "claim": claim,
            "score": best_score,
            "status": status,
            "detail": detail,
            "evidence": best_match
        })

    average = (
        round(
            sum(item["score"] for item in findings) / len(findings), 1
        )
        if findings else 0
    )

    return {
        "findings": findings,
        "average": average,
        "claim_count": len(findings),
        "review_count": count_reviews(reviews),
        "reviews_provided": bool(reviews.strip()),
        "ad_text": ad_text,
        "product_text": product_text,
        "reviews": reviews,
        "model_type": (
            "Sentence Transformers"
            if similarity_model is not None
            else "Text similarity fallback"
        )
    }


# --------------------------------------------------
# WEBSITE ROUTES
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/audit", methods=["GET", "POST"])
def audit_page():
    global latest_report

    if request.method == "POST":
        ad_text = request.form.get("ad_text", "").strip()
        product_text = request.form.get("product_text", "").strip()
        reviews = request.form.get("reviews", "").strip()

        if not ad_text or not product_text:
            flash(
                "Please enter both the advertisement and product-page text."
            )
            return render_template("audit.html")

        # Optional review-file upload.
        reviews_file = request.files.get("reviews_file")

        if reviews_file and reviews_file.filename:
            try:
                uploaded_text = extract_reviews(reviews_file)

                if not uploaded_text.strip():
                    flash("No readable review text was found in the file.")
                    return render_template("audit.html")

                reviews = "\n".join(
                    part for part in [reviews, uploaded_text] if part
                )

                if len(reviews) > 2_000_000:
                    flash(
                        "The extracted reviews are too large. "
                        "Please upload a smaller file."
                    )
                    return render_template("audit.html")

            except Exception as exc:
                app.logger.warning("Review upload failed: %s", exc)
                flash(
                    f"Could not read the review file: {exc}"
                )
                return render_template("audit.html")

        # Optional advertisement image OCR.
        image = request.files.get("ad_image")

        if image and image.filename:
            image_name = secure_filename(image.filename)
            extension = os.path.splitext(image_name)[1].lower()

            if extension not in ALLOWED_IMAGE_EXTENSIONS:
                flash("Use a PNG, JPG, JPEG or WEBP advertisement image.")
                return render_template("audit.html")

            try:
                image_bytes = image.read()

                if not image_bytes:
                    flash("The uploaded advertisement image is empty.")
                    return render_template("audit.html")

                from PIL import Image
                import pytesseract

                extracted = pytesseract.image_to_string(
                    Image.open(io.BytesIO(image_bytes))
                ).strip()

                if extracted:
                    ad_text = f"{ad_text}\n{extracted}".strip()
                else:
                    flash(
                        "No text was detected in the image. "
                        "You can paste the advertisement text manually."
                    )

            except Exception:
                app.logger.exception("Advertisement OCR failed.")
                flash(
                    "Image text extraction failed. "
                    "Please paste the advertisement text manually."
                )

        latest_report = analyze_claims(
            ad_text, product_text, reviews
        )

        return redirect(url_for("results_page"))

    return render_template("audit.html")


@app.route("/reports")
def results_page():
    return render_template("results.html", report=latest_report)


@app.errorhandler(413)
def file_too_large(_error):
    flash("The uploaded file is too large. Maximum upload size is 8 MB.")
    return redirect(url_for("audit_page"))


if __name__ == "__main__":
    app.run(debug=True)
