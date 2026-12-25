# CV generator

    pip install -r cv-generator/requirements.txt flask pytest
    flask --app webapp/app.py run          # web app on http://127.0.0.1:5000
    pytest                                 # tests
    docker build -t cvgen . && docker run -p 8000:8000 cvgen
    (cd cv-agent && zip -r ../cv-generator-skill.zip cv-generator)   # cv-agent package