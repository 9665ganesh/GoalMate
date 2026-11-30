import pandas as pd
from pathlib import Path

DATA = Path(__file__).resolve().parent / "Data"
skills = pd.read_csv(DATA / "GoalMate_skills.csv", dtype=str, keep_default_na=False)
resource_rows = pd.read_csv(DATA / "GoalMate_resources.csv", dtype=str, keep_default_na=False)

videos = {
    "ai": ("68FcZUpgC7w", "AI Engineer Full Course | 16+ Hours | Beginner to Pro | Build Real AI Projects", "The iScale"),
    "genai": ("3iFMc6ELt7k", "Generative AI Full Course 2026 | LLMs, RAG, AI Agents & Projects", "Sagar Chouksey"),
    "rag": ("ZvY0JAaTuJ0", "RAG Course: Build Retrieval-Augmented Generation Applications", ""),
    "python": ("7wnove7K-ZQ", "Introduction to Programming & Python | Python Tutorial - Day #1", "CodeWithHarry"),
    "python_data": ("wUSDVGivd-8", "Python for Data Analytics - Full Course for Beginners", "Luke Barousse"),
    "react": ("-mJFZp84TIY", "Introduction to React Js + Installation | Complete React Course in Hindi #1", "CodeWithHarry"),
    "java": ("WJD8qcYiqm0", "Java Full Course | Learn Java in One Video (8 Hours)", "Coding With Sagar"),
    "sql": ("yE6tIle64tU", "SQL Tutorial for Beginners (Complete Course using MySQL)", "CodeWithHarry"),
    "bi": ("FwjaHCVNBWA", "Power BI for Data Analytics - Full Course for Beginners", "Luke Barousse"),
    "go": ("V-lI7AmusGs", "Go Programming - Full Course", "Tech With Tim"),
    "rust": ("rQ_J9WH6CGk", "Rust Programming Full Course | Learn in 2024", "BekBrace"),
    "android": ("blKkRoZPxLc", "Android & Kotlin Development Masterclass – Full Course", "Programming with Alex"),
    "linux": ("ldgl9Bd3lLg", "Linux Tutorial For Beginners | Complete Linux Course for DevOps", "CodeWithHarry"),
    "cv": ("oXlwWbU8l2o", "OpenCV Course: Computer Vision for Beginners", "freeCodeCamp.org"),
    "ux": ("QJBP2uy8LcU", "Free Figma UX Design UI Essentials Course", "BYOL"),
    "security": ("v3iUx2SNspY", "Cyber Security Full Course for Beginners in 11 Hours", "WsCube Tech"),
    "dataeng": ("UjhFbq4uU2Y", "SQL for Data Engineering - Full Course for Beginners", "Luke Barousse"),
    "aws": ("NhDYbskXRgc", "AWS Cloud Practitioner Certification Course", "freeCodeCamp.org"),
    "game": ("gB1F9G0JXOo", "Learn Unity - Beginner's Game Development Tutorial", "freeCodeCamp.org"),
    "product": ("0p5YPBl_uBI", "Product Management Full Course 2026 | Tutorial For Beginners", "Simplilearn"),
    "node": ("XdH3gpcwnoA", "Node JS Full Course 2026 | Complete Backend Development Course", "AceDevHub"),
    "dotnet": ("Z5JS36NlJiU", "C# for Beginners | Full 2-hour course", "dotNET"),
    "testing": ("QJqNYhiHysM", "QA Manual Testing Full Course for Beginners Part-1", ""),
    "dsa": ("mj4kU-XDI3I", "Data Structures and Algorithms Full Course", "Coding With Sagar"),
    "c": ("aZb0iu4uGwA", "C Programming Tutorial For Beginners", "CodeWithHarry"),
}

explicit_docs = {
    "S039": "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-fall-2011/",
    "S040": "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-fall-2011/",
    "S042": "https://github.com/donnemartin/system-design-primer",
    "S044": "https://pages.cs.wisc.edu/~remzi/OSTEP/",
    "S046": "https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/",
    "S047": "https://ocw.mit.edu/courses/18-01sc-single-variable-calculus-fall-2010/",
    "S048": "https://stat110.hsites.harvard.edu/",
    "S052": "https://www.statsmodels.org/stable/examples/index.html",
    "S053": "https://docs.scipy.org/doc/scipy/tutorial/stats.html",
    "S060": "https://help.tableau.com/current/pro/desktop/en-us/data_stories.htm",
    "S070": "https://pytorch.org/tutorials/beginner/blitz/cifar10_tutorial.html",
    "S071": "https://www.tensorflow.org/guide/keras/rnn",
    "S075": "https://www.tensorflow.org/tutorials/generative/dcgan",
    "S077": "https://keras.io/examples/generative/vae/",
    "S078": "https://pytorch-geometric.readthedocs.io/en/latest/",
    "S079": "https://scikit-learn.org/stable/unsupervised_learning.html",
    "S080": "https://scikit-learn.org/stable/supervised_learning.html",
    "S081": "https://scikit-learn.org/stable/modules/ensemble.html",
    "S084": "https://scikit-learn.org/stable/modules/model_evaluation.html",
    "S087": "https://www.tensorflow.org/recommenders",
    "S088": "https://scikit-learn.org/stable/modules/outlier_detection.html",
    "S091": "https://huggingface.co/docs/transformers/tasks/sequence_classification",
    "S092": "https://spacy.io/usage/linguistic-features#named-entities",
    "S093": "https://huggingface.co/docs/transformers/tasks/translation",
    "S095": "https://pytorch.org/vision/stable/models.html",
    "S097": "https://docs.opencv.org/4.x/d3/dc0/group__imgproc__shape.html",
    "S098": "https://docs.opencv.org/4.x/da/d60/tutorial_face_main.html",
    "S099": "https://github.com/tesseract-ocr/tesseract",
    "S100": "https://huggingface.co/docs/transformers/index",
    "S102": "https://platform.openai.com/docs/guides/prompt-engineering",
    "S103": "https://platform.openai.com/docs/guides/embeddings",
    "S104": "https://qdrant.tech/documentation/",
    "S112": "https://platform.openai.com/docs/guides/function-calling",
    "S114": "https://huggingface.co/docs/transformers/training",
    "S116": "https://docs.ragas.io/",
    "S118": "https://huggingface.co/docs/transformers/tasks/image_text_to_text",
    "S124": "https://mlflow.org/docs/latest/ml/deployment/",
    "S125": "https://prometheus.io/docs/introduction/overview/",
    "S126": "https://docs.feast.dev/",
    "S129": "https://developer.mozilla.org/en-US/docs/Learn/CSS/CSS_layout/Responsive_Design",
    "S138": "https://redux.js.org/introduction/getting-started",
    "S155": "https://docs.aws.amazon.com/prescriptive-guidance/latest/modernization-decomposing-monoliths/welcome.html",
    "S157": "https://owasp.org/www-project-api-security/",
    "S163": "https://redis.io/docs/latest/",
    "S164": "https://docs.aws.amazon.com/lambda/latest/dg/welcome.html",
    "S178": "https://www.postgresql.org/docs/current/admin.html",
    "S179": "https://docs.getdbt.com/docs/build/data-models",
    "S180": "https://cloud.google.com/architecture/dw2-bigquery",
    "S181": "https://docs.getdbt.com/docs/introduction",
    "S188": "https://docs.aws.amazon.com/lake-formation/latest/dg/what-is-lake-formation.html",
    "S189": "https://docs.github.com/en/get-started/using-git/about-git",
    "S196": "https://docs.github.com/en/actions",
    "S205": "https://sre.google/sre-book/table-of-contents/",
    "S206": "https://www.gnu.org/software/bash/manual/",
    "S214": "https://docs.aws.amazon.com/security/",
    "S218": "https://csrc.nist.gov/projects/cryptographic-standards-and-guidelines",
    "S219": "https://owasp.org/www-project-web-security-testing-guide/latest/",
    "S220": "https://owasp.org/www-project-web-security-testing-guide/latest/",
    "S226": "https://docs.splunk.com/Documentation/Splunk/latest/SearchTutorial/WelcometotheSearchTutorial",
    "S227": "https://csrc.nist.gov/pubs/sp/800/61/r3/final",
    "S228": "https://attack.mitre.org/",
    "S229": "https://csrc.nist.gov/pubs/sp/800/86/final",
    "S230": "https://owasp.org/www-community/Threat_Modeling",
    "S231": "https://www.nist.gov/cyberframework",
    "S232": "https://owasp.org/www-project-devsecops-guideline/",
    "S240": "https://istqb.org/certifications/certified-tester-foundation-level/",
    "S241": "https://docs.pytest.org/en/stable/how-to/assert.html",
    "S248": "https://playwright.dev/docs/intro",
    "S250": "https://scrumguides.org/scrum-guide.html",
    "S252": "https://www.iiba.org/business-analysis-standards-and-information/babok/",
    "S253": "https://www.iiba.org/business-analysis-standards-and-information/babok/",
    "S254": "https://scrumguides.org/scrum-guide.html",
    "S256": "https://developers.google.com/style",
    "S257": "https://owl.purdue.edu/owl/general_writing/academic_writing/communication_strategies_for_technical_professionals/index.html",
    "S258": "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-fall-2011/",
    "S259": "https://m3.material.io/",
    "S261": "https://www.nngroup.com/articles/user-research-methods/",
    "S264": "https://docs.unity3d.com/Manual/index.html",
    "S267": "https://docs.arduino.cc/",
    "S273": "https://quantum.ibm.com/docs/en/guides",
    "S275": "https://docs.oasis-open.org/mqtt/mqtt/v5.0/mqtt-v5.0.html",
}

category_docs = {
    "Computer Science": "https://ocw.mit.edu/courses/6-006-introduction-to-algorithms-fall-2011/",
    "Data Science": "https://docs.scipy.org/doc/scipy/tutorial/stats.html",
    "Data Analytics": "https://help.tableau.com/current/pro/desktop/en-us/data_stories.htm",
    "Deep Learning": "https://pytorch.org/tutorials/",
    "AI/ML": "https://scikit-learn.org/stable/user_guide.html",
    "Generative AI": "https://huggingface.co/docs/transformers/index",
    "Machine Learning Operations": "https://mlflow.org/docs/latest/ml/",
    "Frontend": "https://developer.mozilla.org/en-US/docs/Learn/CSS",
    "Backend": "https://fastapi.tiangolo.com/",
    "Cybersecurity": "https://owasp.org/www-project-web-security-testing-guide/latest/",
    "Cloud": "https://docs.aws.amazon.com/",
    "Database": "https://www.postgresql.org/docs/current/",
    "Data Engineering": "https://docs.getdbt.com/",
    "Developer Tools": "https://docs.github.com/",
    "DevOps": "https://docs.docker.com/",
    "Mobile Development": "https://developer.android.com/",
    "Testing": "https://playwright.dev/docs/intro",
    "Business": "https://scrumguides.org/scrum-guide.html",
    "Design": "https://m3.material.io/",
    "Game Development": "https://docs.unity3d.com/Manual/index.html",
    "Blockchain": "https://ethereum.org/en/developers/docs/",
    "Embedded Systems": "https://docs.arduino.cc/",
}


def select_video(name, category):
    n, c = name.lower(), category.lower()
    if n == "python": return "python", "skill"
    if n in {"numpy", "pandas", "polars", "r", "matplotlib", "seaborn", "plotly", "statistics", "data cleaning", "exploratory data analysis", "a/b testing", "hypothesis testing", "time series analysis", "data storytelling", "microsoft excel"}: return "python_data", "topic"
    if n in {"sql", "postgresql", "mysql", "sqlite", "sql server", "oracle database", "advanced sql", "database administration", "database design", "mongodb", "redis", "elasticsearch", "cassandra", "neo4j", "dynamodb"}: return "sql", "topic"
    if n in {"data modeling", "data warehousing", "etl", "data lakes", "apache kafka", "apache spark", "hadoop", "apache airflow", "dbt", "snowflake", "bigquery", "dask"}: return "dataeng", "topic"
    if n in {"computer vision", "opencv", "image classification", "object detection", "image segmentation", "face recognition", "ocr", "convolutional neural networks"}: return "cv", "topic"
    if n == "rag": return "rag", "skill"
    if c == "generative ai" or n in {"large language models", "generative ai", "prompt engineering", "embeddings", "vector databases", "pinecone", "chromadb", "faiss", "langchain", "llamaindex", "langgraph", "ai agents", "function calling", "openai api", "fine-tuning", "peft and lora", "llm evaluation", "multimodal ai"}: return "genai", "topic"
    if c in {"ai/ml", "deep learning"} or n in {"machine learning", "scikit-learn", "pytorch", "tensorflow", "keras", "jax", "recommender systems", "anomaly detection", "xgboost", "lightgbm", "transformers", "reinforcement learning"}: return "ai", "topic"
    if n in {"react", "javascript", "typescript", "html", "css", "responsive design", "state management", "react native"}: return "react", "topic"
    if n in {"node.js", "express.js", "rest api", "graphql", "websockets", "grpc", "microservices", "authentication and authorization", "fastapi", "flask", "django"}: return "node", "topic"
    if n == "java": return "java", "skill"
    if n == "go": return "go", "skill"
    if n == "rust": return "rust", "skill"
    if n in {"c#", ".net"}: return "dotnet", "skill"
    if n in {"android development", "jetpack compose", "kotlin"}: return "android", "topic"
    if c == "cybersecurity": return "security", "topic"
    if c == "cloud" or n in {"aws", "azure", "google cloud"}: return "aws", "topic"
    if c == "devops" or n in {"linux", "docker", "kubernetes", "terraform", "ansible", "jenkins", "nginx", "prometheus", "grafana"}: return "linux", "topic"
    if c == "testing" or n in {"software testing", "unit testing", "test automation", "pytest", "junit", "selenium", "playwright", "cypress", "postman", "performance testing"}: return "testing", "topic"
    if c == "business": return "product", "topic"
    if c == "design" or n in {"figma", "user research", "ui/ux design"}: return "ux", "topic"
    if c == "game development" or n in {"unity", "unreal engine", "game development"}: return "game", "topic"
    if n in {"data structures", "algorithms", "object-oriented programming", "system design", "computer networks", "operating systems"} or c == "computer science": return "dsa", "topic"
    if n in {"c", "c++"}: return "c", "topic"
    if c in {"data visualization", "data analytics"}: return "bi", "topic"
    if c == "data engineering": return "dataeng", "topic"
    if c == "database": return "sql", "topic"
    if c == "embedded systems": return "python", "foundation"
    if c == "developer tools" or c == "programming": return "python", "foundation"
    if c == "machine learning operations": return "ai", "topic"
    return "python", "foundation"


doc_by_skill = {}
for sid, group in resource_rows.groupby("skill_id"):
    doc_by_skill[sid] = next((x.strip() for x in group.documentation_url if x.strip().startswith("http")), "")

records = []
for row in skills.to_dict("records"):
    sid, name, category = row["skill_id"], row["skill_name"], row["category"]
    existing = row["documentation_url"].strip()
    doc = existing if existing.startswith("http") else doc_by_skill.get(sid, "")
    source = "skills_dataset" if existing.startswith("http") else "resources_dataset" if doc else "curated_reference"
    if not doc:
        doc = explicit_docs.get(sid, category_docs.get(category, "https://docs.github.com/"))
    key, scope = select_video(name, category)
    video_id, video_title, creator = videos[key]
    records.append({
        "skill_id": sid,
        "skill_name": name,
        "category": category,
        "documentation_url": doc,
        "documentation_source": source,
        "video_url": "https://www.youtube.com/watch?v=" + video_id,
        "video_title": video_title,
        "video_creator": creator,
        "video_match_scope": scope,
    })

output = DATA / "GoalMate_skill_learning_resources.csv"
pd.DataFrame(records).to_csv(output, index=False, encoding="utf-8", lineterminator="\n")
