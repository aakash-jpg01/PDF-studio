import os

from flask import Flask, render_template, request
from werkzeug.utils import secure_filename

from pdf_reader import extract_text_from_pdf
from summarizer import summarize_text

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# Create uploads folder if it doesn't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

os.makedirs("output", exist_ok=True)

@app.route("/", methods=["GET", "POST"])
def home():

    summary = ""

    if request.method == "POST":

        try:

            # Get uploaded PDF
            pdf = request.files.get("pdf")

            # Get selected summary style
            style = request.form.get("style", "Short Summary")

            if pdf and pdf.filename != "":

                # Save uploaded file
                filename = secure_filename(pdf.filename)

                filepath = os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    filename
                )

                pdf.save(filepath)

                print("PDF Saved :", filepath)

                # Extract text
                text = extract_text_from_pdf(filepath)

                print("Text Length :", len(text))

                if text.strip() == "":
                    summary = "No text found inside PDF."

                else:

                    # Generate summary
                    summary = summarize_text(text, style).strip()

                    print("Summary Generated Successfully")

            else:

                summary = "Please select a PDF."

        except Exception as e:

            print(e)

            summary = str(e)

    return render_template(
        "index.html",
        summary=summary
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)