"""Seed admin-managed target role profiles (PHASE.md Phase 2).

Idempotent: inserts any role whose name does not exist yet, so it is safe to run
repeatedly and safe to call on startup (self-heal, like DSA challenges).
Run standalone:  python -m backend.seed_roles
"""

import asyncio

from sqlalchemy import select

from backend.database import async_session, engine, Base
from backend.models.target_role import TargetRoleProfile

ROLES = [
    {
        "name": "Backend Engineer",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "sql", "weight": 1.0, "min_depth": "working"},
            {"skill": "rest api", "weight": 1.0, "min_depth": "working"},
            {"skill": "git", "weight": 0.8, "min_depth": "basic"},
            {"skill": "docker", "weight": 0.7, "min_depth": "basic"},
            {"skill": "databases", "weight": 0.8, "min_depth": "working"},
            {"skill": "data structures", "weight": 0.8, "min_depth": "working"},
        ],
    },
    {
        "name": "Frontend Engineer",
        "required_skills": [
            {"skill": "javascript", "weight": 1.0, "min_depth": "working"},
            {"skill": "react", "weight": 1.0, "min_depth": "working"},
            {"skill": "html", "weight": 0.8, "min_depth": "working"},
            {"skill": "css", "weight": 0.8, "min_depth": "working"},
            {"skill": "typescript", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
            {"skill": "rest api", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Full-Stack Engineer",
        "required_skills": [
            {"skill": "javascript", "weight": 1.0, "min_depth": "working"},
            {"skill": "react", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.9, "min_depth": "working"},
            {"skill": "sql", "weight": 0.9, "min_depth": "working"},
            {"skill": "rest api", "weight": 0.9, "min_depth": "working"},
            {"skill": "git", "weight": 0.8, "min_depth": "basic"},
            {"skill": "docker", "weight": 0.5, "min_depth": "basic"},
        ],
    },
    {
        "name": "Data Scientist",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "sql", "weight": 0.9, "min_depth": "working"},
            {"skill": "machine learning", "weight": 1.0, "min_depth": "working"},
            {"skill": "pandas", "weight": 0.9, "min_depth": "working"},
            {"skill": "numpy", "weight": 0.8, "min_depth": "working"},
            {"skill": "statistics", "weight": 0.8, "min_depth": "working"},
            {"skill": "data visualization", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "Data Analyst",
        "required_skills": [
            {"skill": "sql", "weight": 1.0, "min_depth": "working"},
            {"skill": "excel", "weight": 0.8, "min_depth": "working"},
            {"skill": "data visualization", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.7, "min_depth": "basic"},
            {"skill": "statistics", "weight": 0.7, "min_depth": "basic"},
            {"skill": "pandas", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Data Engineer",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "sql", "weight": 1.0, "min_depth": "working"},
            {"skill": "databases", "weight": 1.0, "min_depth": "working"},
            {"skill": "data pipelines", "weight": 0.9, "min_depth": "working"},
            {"skill": "docker", "weight": 0.7, "min_depth": "basic"},
            {"skill": "cloud", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "ML Engineer",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "machine learning", "weight": 1.0, "min_depth": "working"},
            {"skill": "pandas", "weight": 0.8, "min_depth": "working"},
            {"skill": "numpy", "weight": 0.8, "min_depth": "working"},
            {"skill": "scikit-learn", "weight": 0.7, "min_depth": "basic"},
            {"skill": "sql", "weight": 0.6, "min_depth": "basic"},
            {"skill": "deep learning", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "AI Engineer",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "machine learning", "weight": 1.0, "min_depth": "working"},
            {"skill": "deep learning", "weight": 0.9, "min_depth": "working"},
            {"skill": "pytorch", "weight": 0.7, "min_depth": "basic"},
            {"skill": "nlp", "weight": 0.6, "min_depth": "basic"},
            {"skill": "rest api", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "MLOps Engineer",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "machine learning", "weight": 0.8, "min_depth": "basic"},
            {"skill": "docker", "weight": 1.0, "min_depth": "working"},
            {"skill": "ci/cd", "weight": 0.9, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.9, "min_depth": "working"},
            {"skill": "kubernetes", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.8, "min_depth": "basic"},
        ],
    },
    {
        "name": "DevOps Engineer",
        "required_skills": [
            {"skill": "linux", "weight": 1.0, "min_depth": "working"},
            {"skill": "docker", "weight": 1.0, "min_depth": "working"},
            {"skill": "ci/cd", "weight": 1.0, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.9, "min_depth": "working"},
            {"skill": "kubernetes", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.8, "min_depth": "basic"},
            {"skill": "python", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Cloud Engineer",
        "required_skills": [
            {"skill": "cloud", "weight": 1.0, "min_depth": "working"},
            {"skill": "linux", "weight": 0.9, "min_depth": "working"},
            {"skill": "networking", "weight": 0.8, "min_depth": "working"},
            {"skill": "docker", "weight": 0.8, "min_depth": "basic"},
            {"skill": "ci/cd", "weight": 0.7, "min_depth": "basic"},
            {"skill": "security", "weight": 0.6, "min_depth": "basic"},
            {"skill": "python", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Site Reliability Engineer",
        "required_skills": [
            {"skill": "linux", "weight": 1.0, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.9, "min_depth": "working"},
            {"skill": "docker", "weight": 0.8, "min_depth": "working"},
            {"skill": "kubernetes", "weight": 0.8, "min_depth": "basic"},
            {"skill": "monitoring", "weight": 0.8, "min_depth": "working"},
            {"skill": "python", "weight": 0.7, "min_depth": "basic"},
            {"skill": "ci/cd", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "Cybersecurity Engineer",
        "required_skills": [
            {"skill": "networking", "weight": 1.0, "min_depth": "working"},
            {"skill": "linux", "weight": 0.9, "min_depth": "working"},
            {"skill": "security", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.7, "min_depth": "basic"},
            {"skill": "cryptography", "weight": 0.6, "min_depth": "basic"},
            {"skill": "web security", "weight": 0.8, "min_depth": "working"},
        ],
    },
    {
        "name": "Mobile App Developer",
        "required_skills": [
            {"skill": "javascript", "weight": 0.8, "min_depth": "working"},
            {"skill": "react native", "weight": 0.8, "min_depth": "working"},
            {"skill": "mobile development", "weight": 1.0, "min_depth": "working"},
            {"skill": "rest api", "weight": 0.8, "min_depth": "working"},
            {"skill": "git", "weight": 0.7, "min_depth": "basic"},
            {"skill": "ui design", "weight": 0.5, "min_depth": "basic"},
        ],
    },
    {
        "name": "Android Developer",
        "required_skills": [
            {"skill": "kotlin", "weight": 1.0, "min_depth": "working"},
            {"skill": "java", "weight": 0.7, "min_depth": "basic"},
            {"skill": "android", "weight": 1.0, "min_depth": "working"},
            {"skill": "rest api", "weight": 0.8, "min_depth": "working"},
            {"skill": "sql", "weight": 0.6, "min_depth": "basic"},
            {"skill": "git", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "iOS Developer",
        "required_skills": [
            {"skill": "swift", "weight": 1.0, "min_depth": "working"},
            {"skill": "ios", "weight": 1.0, "min_depth": "working"},
            {"skill": "rest api", "weight": 0.8, "min_depth": "working"},
            {"skill": "ui design", "weight": 0.6, "min_depth": "basic"},
            {"skill": "git", "weight": 0.7, "min_depth": "basic"},
            {"skill": "xcode", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Game Developer",
        "required_skills": [
            {"skill": "c++", "weight": 0.9, "min_depth": "working"},
            {"skill": "c#", "weight": 0.8, "min_depth": "working"},
            {"skill": "game development", "weight": 1.0, "min_depth": "working"},
            {"skill": "data structures", "weight": 0.8, "min_depth": "working"},
            {"skill": "unity", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Embedded Systems Engineer",
        "required_skills": [
            {"skill": "c", "weight": 1.0, "min_depth": "working"},
            {"skill": "c++", "weight": 0.9, "min_depth": "working"},
            {"skill": "embedded systems", "weight": 1.0, "min_depth": "working"},
            {"skill": "microcontrollers", "weight": 0.8, "min_depth": "working"},
            {"skill": "linux", "weight": 0.6, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "QA / Automation Engineer",
        "required_skills": [
            {"skill": "testing", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.8, "min_depth": "working"},
            {"skill": "selenium", "weight": 0.8, "min_depth": "basic"},
            {"skill": "api testing", "weight": 0.8, "min_depth": "working"},
            {"skill": "sql", "weight": 0.6, "min_depth": "basic"},
            {"skill": "git", "weight": 0.7, "min_depth": "basic"},
            {"skill": "ci/cd", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Blockchain Developer",
        "required_skills": [
            {"skill": "javascript", "weight": 0.8, "min_depth": "working"},
            {"skill": "solidity", "weight": 1.0, "min_depth": "working"},
            {"skill": "blockchain", "weight": 1.0, "min_depth": "working"},
            {"skill": "smart contracts", "weight": 0.9, "min_depth": "working"},
            {"skill": "cryptography", "weight": 0.6, "min_depth": "basic"},
            {"skill": "git", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "Computer Vision Engineer",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "machine learning", "weight": 0.9, "min_depth": "working"},
            {"skill": "computer vision", "weight": 1.0, "min_depth": "working"},
            {"skill": "opencv", "weight": 0.8, "min_depth": "working"},
            {"skill": "deep learning", "weight": 0.8, "min_depth": "working"},
            {"skill": "numpy", "weight": 0.7, "min_depth": "working"},
        ],
    },
    {
        "name": "NLP Engineer",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "machine learning", "weight": 0.9, "min_depth": "working"},
            {"skill": "nlp", "weight": 1.0, "min_depth": "working"},
            {"skill": "deep learning", "weight": 0.8, "min_depth": "working"},
            {"skill": "pytorch", "weight": 0.6, "min_depth": "basic"},
            {"skill": "sql", "weight": 0.5, "min_depth": "basic"},
        ],
    },
    {
        "name": "Database Administrator",
        "required_skills": [
            {"skill": "sql", "weight": 1.0, "min_depth": "working"},
            {"skill": "databases", "weight": 1.0, "min_depth": "working"},
            {"skill": "linux", "weight": 0.7, "min_depth": "basic"},
            {"skill": "python", "weight": 0.5, "min_depth": "basic"},
            {"skill": "backup and recovery", "weight": 0.8, "min_depth": "working"},
            {"skill": "security", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Software Engineer",
        "required_skills": [
            {"skill": "python", "weight": 0.8, "min_depth": "working"},
            {"skill": "data structures", "weight": 1.0, "min_depth": "working"},
            {"skill": "algorithms", "weight": 1.0, "min_depth": "working"},
            {"skill": "git", "weight": 0.8, "min_depth": "basic"},
            {"skill": "sql", "weight": 0.7, "min_depth": "basic"},
            {"skill": "rest api", "weight": 0.6, "min_depth": "basic"},
            {"skill": "testing", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Network Engineer",
        "required_skills": [
            {"skill": "networking", "weight": 1.0, "min_depth": "working"},
            {"skill": "linux", "weight": 0.8, "min_depth": "working"},
            {"skill": "security", "weight": 0.7, "min_depth": "basic"},
            {"skill": "python", "weight": 0.6, "min_depth": "basic"},
            {"skill": "cloud", "weight": 0.6, "min_depth": "basic"},
            {"skill": "monitoring", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Penetration Tester",
        "required_skills": [
            {"skill": "security", "weight": 1.0, "min_depth": "working"},
            {"skill": "networking", "weight": 1.0, "min_depth": "working"},
            {"skill": "linux", "weight": 0.9, "min_depth": "working"},
            {"skill": "python", "weight": 0.8, "min_depth": "working"},
            {"skill": "web security", "weight": 0.9, "min_depth": "working"},
            {"skill": "cryptography", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Cloud Security Engineer",
        "required_skills": [
            {"skill": "cloud", "weight": 1.0, "min_depth": "working"},
            {"skill": "security", "weight": 1.0, "min_depth": "working"},
            {"skill": "linux", "weight": 0.8, "min_depth": "working"},
            {"skill": "networking", "weight": 0.8, "min_depth": "working"},
            {"skill": "docker", "weight": 0.6, "min_depth": "basic"},
            {"skill": "python", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Platform Engineer",
        "required_skills": [
            {"skill": "linux", "weight": 1.0, "min_depth": "working"},
            {"skill": "docker", "weight": 1.0, "min_depth": "working"},
            {"skill": "kubernetes", "weight": 0.9, "min_depth": "working"},
            {"skill": "ci/cd", "weight": 0.9, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.8, "min_depth": "working"},
            {"skill": "python", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "Solutions Architect",
        "required_skills": [
            {"skill": "cloud", "weight": 1.0, "min_depth": "working"},
            {"skill": "system design", "weight": 1.0, "min_depth": "working"},
            {"skill": "databases", "weight": 0.8, "min_depth": "working"},
            {"skill": "networking", "weight": 0.7, "min_depth": "basic"},
            {"skill": "security", "weight": 0.7, "min_depth": "basic"},
            {"skill": "rest api", "weight": 0.7, "min_depth": "working"},
        ],
    },
    {
        "name": "Robotics Engineer",
        "required_skills": [
            {"skill": "python", "weight": 0.9, "min_depth": "working"},
            {"skill": "c++", "weight": 0.9, "min_depth": "working"},
            {"skill": "robotics", "weight": 1.0, "min_depth": "working"},
            {"skill": "embedded systems", "weight": 0.7, "min_depth": "basic"},
            {"skill": "machine learning", "weight": 0.6, "min_depth": "basic"},
            {"skill": "linux", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "AR/VR Developer",
        "required_skills": [
            {"skill": "c#", "weight": 0.9, "min_depth": "working"},
            {"skill": "unity", "weight": 0.9, "min_depth": "working"},
            {"skill": "3d graphics", "weight": 0.8, "min_depth": "working"},
            {"skill": "c++", "weight": 0.6, "min_depth": "basic"},
            {"skill": "javascript", "weight": 0.5, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Business Intelligence Engineer",
        "required_skills": [
            {"skill": "sql", "weight": 1.0, "min_depth": "working"},
            {"skill": "data visualization", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.7, "min_depth": "basic"},
            {"skill": "statistics", "weight": 0.7, "min_depth": "basic"},
            {"skill": "databases", "weight": 0.8, "min_depth": "working"},
            {"skill": "excel", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Salesforce Developer",
        "required_skills": [
            {"skill": "salesforce", "weight": 1.0, "min_depth": "working"},
            {"skill": "apex", "weight": 0.9, "min_depth": "working"},
            {"skill": "javascript", "weight": 0.7, "min_depth": "basic"},
            {"skill": "sql", "weight": 0.6, "min_depth": "basic"},
            {"skill": "rest api", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.5, "min_depth": "basic"},
        ],
    },
    {
        "name": "Systems Engineer",
        "required_skills": [
            {"skill": "linux", "weight": 1.0, "min_depth": "working"},
            {"skill": "networking", "weight": 0.8, "min_depth": "working"},
            {"skill": "python", "weight": 0.7, "min_depth": "basic"},
            {"skill": "cloud", "weight": 0.7, "min_depth": "basic"},
            {"skill": "docker", "weight": 0.6, "min_depth": "basic"},
            {"skill": "security", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Firmware Engineer",
        "required_skills": [
            {"skill": "c", "weight": 1.0, "min_depth": "working"},
            {"skill": "c++", "weight": 0.8, "min_depth": "working"},
            {"skill": "embedded systems", "weight": 1.0, "min_depth": "working"},
            {"skill": "microcontrollers", "weight": 0.9, "min_depth": "working"},
            {"skill": "linux", "weight": 0.5, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Application Security Engineer",
        "required_skills": [
            {"skill": "security", "weight": 1.0, "min_depth": "working"},
            {"skill": "web security", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.7, "min_depth": "basic"},
            {"skill": "javascript", "weight": 0.6, "min_depth": "basic"},
            {"skill": "rest api", "weight": 0.7, "min_depth": "basic"},
            {"skill": "networking", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "SOC Analyst",
        "required_skills": [
            {"skill": "security", "weight": 1.0, "min_depth": "working"},
            {"skill": "networking", "weight": 0.9, "min_depth": "working"},
            {"skill": "linux", "weight": 0.8, "min_depth": "working"},
            {"skill": "monitoring", "weight": 0.8, "min_depth": "working"},
            {"skill": "python", "weight": 0.5, "min_depth": "basic"},
            {"skill": "incident response", "weight": 0.8, "min_depth": "basic"},
        ],
    },
    {
        "name": "Data Architect",
        "required_skills": [
            {"skill": "sql", "weight": 1.0, "min_depth": "working"},
            {"skill": "databases", "weight": 1.0, "min_depth": "working"},
            {"skill": "data pipelines", "weight": 0.8, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.7, "min_depth": "basic"},
            {"skill": "python", "weight": 0.6, "min_depth": "basic"},
            {"skill": "system design", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "Analytics Engineer",
        "required_skills": [
            {"skill": "sql", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.8, "min_depth": "working"},
            {"skill": "data pipelines", "weight": 0.8, "min_depth": "working"},
            {"skill": "data visualization", "weight": 0.8, "min_depth": "working"},
            {"skill": "databases", "weight": 0.8, "min_depth": "working"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "DevSecOps Engineer",
        "required_skills": [
            {"skill": "devops", "weight": 0.8, "min_depth": "working"},
            {"skill": "security", "weight": 1.0, "min_depth": "working"},
            {"skill": "ci/cd", "weight": 1.0, "min_depth": "working"},
            {"skill": "docker", "weight": 0.8, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.8, "min_depth": "basic"},
            {"skill": "linux", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "Infrastructure Engineer",
        "required_skills": [
            {"skill": "linux", "weight": 1.0, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.9, "min_depth": "working"},
            {"skill": "docker", "weight": 0.8, "min_depth": "working"},
            {"skill": "networking", "weight": 0.8, "min_depth": "working"},
            {"skill": "ci/cd", "weight": 0.7, "min_depth": "basic"},
            {"skill": "python", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Linux System Administrator",
        "required_skills": [
            {"skill": "linux", "weight": 1.0, "min_depth": "working"},
            {"skill": "networking", "weight": 0.8, "min_depth": "working"},
            {"skill": "bash", "weight": 0.8, "min_depth": "working"},
            {"skill": "security", "weight": 0.7, "min_depth": "basic"},
            {"skill": "docker", "weight": 0.5, "min_depth": "basic"},
            {"skill": "python", "weight": 0.5, "min_depth": "basic"},
        ],
    },
    {
        "name": "Cloud Architect",
        "required_skills": [
            {"skill": "cloud", "weight": 1.0, "min_depth": "working"},
            {"skill": "system design", "weight": 1.0, "min_depth": "working"},
            {"skill": "networking", "weight": 0.8, "min_depth": "working"},
            {"skill": "security", "weight": 0.7, "min_depth": "basic"},
            {"skill": "docker", "weight": 0.7, "min_depth": "basic"},
            {"skill": "databases", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "Generative AI Engineer",
        "required_skills": [
            {"skill": "python", "weight": 1.0, "min_depth": "working"},
            {"skill": "machine learning", "weight": 0.9, "min_depth": "working"},
            {"skill": "llm", "weight": 1.0, "min_depth": "working"},
            {"skill": "nlp", "weight": 0.8, "min_depth": "working"},
            {"skill": "rest api", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Big Data Engineer",
        "required_skills": [
            {"skill": "python", "weight": 0.9, "min_depth": "working"},
            {"skill": "sql", "weight": 1.0, "min_depth": "working"},
            {"skill": "big data", "weight": 1.0, "min_depth": "working"},
            {"skill": "data pipelines", "weight": 0.9, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.7, "min_depth": "basic"},
            {"skill": "databases", "weight": 0.8, "min_depth": "working"},
        ],
    },
    {
        "name": "IoT Engineer",
        "required_skills": [
            {"skill": "embedded systems", "weight": 0.9, "min_depth": "working"},
            {"skill": "python", "weight": 0.8, "min_depth": "working"},
            {"skill": "networking", "weight": 0.8, "min_depth": "working"},
            {"skill": "c", "weight": 0.7, "min_depth": "basic"},
            {"skill": "cloud", "weight": 0.6, "min_depth": "basic"},
            {"skill": "security", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Web Developer",
        "required_skills": [
            {"skill": "html", "weight": 1.0, "min_depth": "working"},
            {"skill": "css", "weight": 1.0, "min_depth": "working"},
            {"skill": "javascript", "weight": 1.0, "min_depth": "working"},
            {"skill": "react", "weight": 0.7, "min_depth": "basic"},
            {"skill": "git", "weight": 0.7, "min_depth": "basic"},
            {"skill": "rest api", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "UI Engineer",
        "required_skills": [
            {"skill": "javascript", "weight": 1.0, "min_depth": "working"},
            {"skill": "html", "weight": 0.9, "min_depth": "working"},
            {"skill": "css", "weight": 1.0, "min_depth": "working"},
            {"skill": "react", "weight": 0.9, "min_depth": "working"},
            {"skill": "typescript", "weight": 0.7, "min_depth": "basic"},
            {"skill": "ui design", "weight": 0.7, "min_depth": "basic"},
        ],
    },
    {
        "name": "API Developer",
        "required_skills": [
            {"skill": "rest api", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.8, "min_depth": "working"},
            {"skill": "sql", "weight": 0.8, "min_depth": "working"},
            {"skill": "databases", "weight": 0.8, "min_depth": "working"},
            {"skill": "git", "weight": 0.7, "min_depth": "basic"},
            {"skill": "docker", "weight": 0.5, "min_depth": "basic"},
        ],
    },
    {
        "name": "Performance Engineer",
        "required_skills": [
            {"skill": "testing", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.7, "min_depth": "basic"},
            {"skill": "monitoring", "weight": 0.9, "min_depth": "working"},
            {"skill": "linux", "weight": 0.7, "min_depth": "basic"},
            {"skill": "databases", "weight": 0.6, "min_depth": "basic"},
            {"skill": "ci/cd", "weight": 0.6, "min_depth": "basic"},
        ],
    },
    {
        "name": "Integration Engineer",
        "required_skills": [
            {"skill": "rest api", "weight": 1.0, "min_depth": "working"},
            {"skill": "python", "weight": 0.8, "min_depth": "working"},
            {"skill": "sql", "weight": 0.8, "min_depth": "working"},
            {"skill": "databases", "weight": 0.7, "min_depth": "working"},
            {"skill": "cloud", "weight": 0.6, "min_depth": "basic"},
            {"skill": "git", "weight": 0.6, "min_depth": "basic"},
        ],
    },
]


async def ensure_target_roles() -> int:
    """Insert any missing target roles. Returns number of roles added."""
    async with async_session() as db:
        existing = {
            r for r in (await db.execute(select(TargetRoleProfile.name))).scalars().all()
        }
        added = 0
        for spec in ROLES:
            if spec["name"] in existing:
                continue
            db.add(TargetRoleProfile(name=spec["name"], required_skills=spec["required_skills"]))
            added += 1
        if added:
            await db.commit()
    return added


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    added = await ensure_target_roles()
    if added == 0:
        print("all roles already present")
    else:
        print(f"added {added} role(s)")


if __name__ == "__main__":
    asyncio.run(main())
