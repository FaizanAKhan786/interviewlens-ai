import os
import re
import pymupdf
from typing import Dict, List, Any

# Canonical skill pattern -> human-readable capitalization map
SKILL_CANONICAL_PATTERNS: Dict[str, str] = {
    r'\bpython\b': 'Python',
    r'\bpytorch\b': 'PyTorch',
    r'\btensorflow\b': 'TensorFlow',
    r'\bkeras\b': 'Keras',
    r'\bkubernetes\b': 'Kubernetes',
    r'\bdocker\b': 'Docker',
    r'\bkafka\b': 'Kafka',
    r'\brabbitmq\b': 'RabbitMQ',
    r'\bredis\b': 'Redis',
    r'\bpostgresql\b': 'PostgreSQL',
    r'\bmysql\b': 'MySQL',
    r'\bmongodb\b': 'MongoDB',
    r'\baws\b': 'AWS',
    r'\bgcp\b': 'GCP',
    r'\bazure\b': 'Azure',
    r'\brag\b': 'RAG',
    r'\bllm\b': 'LLM',
    r'\btransformers\b': 'Transformers',
    r'\bembeddings\b': 'Embeddings',
    r'\bvector\b': 'Vector',
    r'\bfaiss\b': 'FAISS',
    r'\bpinecone\b': 'Pinecone',
    r'\bchroma\b': 'Chroma',
    r'\bweaviate\b': 'Weaviate',
    r'\bspark\b': 'Spark',
    r'\bhadoop\b': 'Hadoop',
    r'\bairflow\b': 'Airflow',
    r'\bci/cd\b': 'CI/CD',
    r'\bgraphql\b': 'GraphQL',
    r'\brest\b': 'REST',
    r'\bgrpc\b': 'gRPC',
    r'\bgo\b': 'Go',
    r'\brust\b': 'Rust',
    r'\bjava\b': 'Java',
    r'c\+\+': 'C++',
    r'\btypescript\b': 'TypeScript',
    r'\bjavascript\b': 'JavaScript',
    r'\breact\b': 'React',
    r'\bnext\.js\b': 'Next.js',
    r'\bnode\.js\b': 'Node.js',
    r'\bfastapi\b': 'FastAPI',
    r'\bflask\b': 'Flask',
    r'\bdistributed systems\b': 'Distributed Systems',
    r'\bmicroservices\b': 'Microservices',
    r'\bmlops\b': 'MLOps',
    r'\bterraform\b': 'Terraform',
    r'\blangchain\b': 'LangChain',
    r'\blanggraph\b': 'LangGraph',
    r'\bvllm\b': 'vLLM',
    r'\bhuggingface\b': 'HuggingFace',
    r'\bopentelemetry\b': 'OpenTelemetry',
    r'\bprometheus\b': 'Prometheus',
    r'\bgrafana\b': 'Grafana',
    r'\bsqlalchemy\b': 'SQLAlchemy',
    r'\bpydantic\b': 'Pydantic',
    r'\bpytest\b': 'Pytest',
    r'\bcuda\b': 'CUDA',
    r'\bray\b': 'Ray',
    r'\bsql\b': 'SQL',
    r'\bs3\b': 'S3',
}


class ResumeParserService:
    @staticmethod
    def extract_text_from_pdf(pdf_path: str) -> str:
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"Resume file not found at {pdf_path}")

        doc = pymupdf.open(pdf_path)
        full_text = []
        for page in doc:
            full_text.append(page.get_text())
        return "\n".join(full_text)

    @staticmethod
    def extract_skills(text: str) -> List[str]:
        lower = text.lower()
        extracted = []
        for pat, canonical_name in SKILL_CANONICAL_PATTERNS.items():
            if re.search(pat, lower):
                extracted.append(canonical_name)
        return sorted(set(extracted))

    @classmethod
    def analyze_resume_alignment(
        cls,
        resume_text: str,
        job_description: str,
        interview_answers: List[str],
    ) -> Dict[str, Any]:
        resume_skills = cls.extract_skills(resume_text)
        jd_skills = cls.extract_skills(job_description) if job_description else []
        combined_answers = " ".join(interview_answers).lower()

        neglected_resume_skills = []
        showcased_resume_skills = []

        for skill in resume_skills:
            if skill.lower() in combined_answers:
                showcased_resume_skills.append(skill)
            else:
                neglected_resume_skills.append(skill)

        unaddressed_jd_skills = [
            s for s in jd_skills
            if s.lower() not in resume_text.lower() and s.lower() not in combined_answers
        ]

        alignment_score = 80
        if resume_skills:
            showcase_ratio = len(showcased_resume_skills) / len(resume_skills)
            alignment_score = int(60 + (showcase_ratio * 35))

        return {
            "alignment_score": alignment_score,
            "detected_resume_skills": resume_skills,
            "showcased_in_interview": showcased_resume_skills[:8],
            "neglected_resume_skills": neglected_resume_skills[:6],
            "unaddressed_jd_requirements": unaddressed_jd_skills[:5],
            "coaching_advice": (
                f"You demonstrated strong proficiency with {', '.join(showcased_resume_skills[:3]) if showcased_resume_skills else 'core competencies'}. "
                f"However, your resume lists {', '.join(neglected_resume_skills[:3]) if neglected_resume_skills else 'advanced tools'}, "
                f"which you did not proactively weave into your architectural answers. In future interviews, connect your past experience directly to these strengths."
            ),
        }
