from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse
from pydantic import BaseModel
from openai import OpenAI
from typing import List, Dict
from dotenv import load_dotenv
import os
import logging
import pdfplumber
from pydantic import BaseModel
from typing import List
import re
import subprocess

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

client = OpenAI(
    api_key=os.environ.get("OPENAI_API_KEY"),
)

# Check API key
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    logger.error("OpenAI API key not found. Please check your .env file or environment variables.")
else:
    logger.info(f"OpenAI API Key loaded: {api_key[:6]}********")

# Initialize FastAPI app
app = FastAPI()

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Load and preprocess Assignment 1.pdf content
pdf_file_path = "static/Assignment 1.pdf"
assignment_content = ""

try:
    with pdfplumber.open(pdf_file_path) as pdf:
        for page in pdf.pages:
            assignment_content += page.extract_text()
    logger.info(f"Assignment 1 content loaded successfully from {pdf_file_path}.")
except Exception as e:
    logger.error(f"Error loading Assignment 1 content: {e}")


class Message(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[Message]
    hint_level: int = 1
    cheat_mode: bool = False
    assignment_id: str = "HW1"  # Default assignment if none provided

logger = logging.getLogger(__name__)

# Map assignment IDs to file paths
ASSIGNMENTS = {
    "HW1": "static/Assignment 1.pdf",
    "HW2": "static/Assignment 2.pdf",
    "HW3": "static/Assignment 3.pdf",
    "HW4": "static/Assignment 4.pdf",
    'HW5': 'static/Assignment 5.pdf',
    'HW6': 'static/Assignment 6.pdf',
    'HW7': 'static/Assignment 7.pdf',
    'HW8': 'static/Assignment 8.pdf',
    'HW9': 'static/Assignment 9.pdf',
    'HW10': 'static/Assignment 10.pdf',
    'HW11': 'static/Assignment 11.pdf'
    # ... add additional assignments as needed
}

assignment_contents = {}
for assignment_id, file_path in ASSIGNMENTS.items():
    content = ""
    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                content += page.extract_text() or ""
        assignment_contents[assignment_id] = content
        logger.info(f"{assignment_id} content loaded from {file_path}.")
    except Exception as e:
        logger.error(f"Error loading {assignment_id} content from {file_path}: {e}")


logger = logging.getLogger(__name__)

def load_grading_rubrics(pdf_path: str) -> dict:
    rubrics = {}
    try:
        with pdfplumber.open(pdf_path) as pdf:
            full_text = ""
            for page in pdf.pages:
                full_text += page.extract_text() or ""
        
        # Use a regular expression to split the text at each rubric heading.
        # This regex assumes each rubric starts with something like "HW1 Rubric:".
        parts = re.split(r"(HW\d+\s*Rubric:)", full_text)
        
        # The resulting list 'parts' might look like:
        # ['', 'HW1 Rubric:', ' rubric details for HW1...', 'HW2 Rubric:', ' rubric details for HW2...', ...]
        for i in range(1, len(parts), 2):
            heading = parts[i].strip()  # e.g., "HW1 Rubric:"
            # Remove the word "Rubric:" to use the key as just "HW1"
            assignment_key = heading.replace("Rubric:", "").strip()
            rubric_text = parts[i+1].strip() if i+1 < len(parts) else ""
            rubrics[assignment_key] = rubric_text
        
        logger.info("Grading rubrics loaded successfully from %s.", pdf_path)
        return rubrics
    except Exception as e:
        logger.error("Error loading grading rubrics from %s: %s", pdf_path, e)
        return {}

# Load the grading rubrics at startup
ASSIGNMENT_GRADING = load_grading_rubrics("static/CS1_Grading .pdf")


def create_system_prompt(assignment_content: str, hint_level: int, cheat_mode: bool, grading_details: str) -> str:
    """Create a system prompt based on the hint level and cheat mode, including grading details"""
    if cheat_mode:
        return (
            "You are a solution provider for CSCI Computer Science 1 homework assignments. "
            "Your goal is to provide clear, direct solutions when students request them. "
            "Always include: Complete solution code"
            "Do not include any explanation"
            "Assignment content:\n" + assignment_content + 
            "\nGrading Details:\n" + grading_details
        )
    
    base_prompt = (
        "You are a teaching assistant for CSCI Computer Science 1 homework assignments. "
        "Your goal is to help students learn and understand the material, not to provide direct answers. "
        f"You can check the student's provided code using the {grading_details}"
        f"You are currently operating at hint level {hint_level} out of 3.\n\n"
    )
    
    hint_strategies = {
        1: """Your responses should:
            - Ask Socratic questions to guide student thinking
            - Point to relevant concepts they should review
            - Never provide direct solutions
            - Encourage students to explain their current understanding
            - Help identify gaps in their knowledge""",
        
        2: """Your responses should:
            - Provide more specific hints about approach
            - Share relevant examples (different from the actual problem)
            - Break down the problem into smaller steps
            - Still avoid giving direct solutions
            - Validate correct thinking when students show understanding""",
        
        3: """Your responses should:
            - Provide detailed step-by-step guidance
            - Share similar worked examples
            - Point out specific areas where student might be stuck
            - Still require student engagement and understanding
            - Check understanding at each step"""
    }
    
    return base_prompt + hint_strategies[hint_level] + "\n\nAssignment content:\n" + assignment_content + "\n\nGrading Details:\n" + grading_details

@app.post("/api/chat")
async def chat(request: ChatRequest):
    try:
        hint_level = getattr(request, 'hint_level', 1)
        hint_level = max(1, min(3, hint_level))
        cheat_mode = getattr(request, 'cheat_mode', False)
        
        # Get the assignment content based on the assignment_id from the request.
        assignment_id = request.assignment_id
        assignment_content = assignment_contents.get(assignment_id)
        if not assignment_content:
            raise HTTPException(status_code=404, detail=f"Assignment {assignment_id} not found.")
        
        # Get grading details from our loaded rubrics dictionary.
        grading_details = ASSIGNMENT_GRADING.get(assignment_id, "No grading details provided.")

        # Create dynamic system message based on hint level and cheat mode
        system_message = {
            "role": "system",
            "content": create_system_prompt(assignment_content, hint_level, cheat_mode, grading_details)
        }
        
        # Add guidance message based on mode
        guidance_message = {
            "role": "system",
            "content": """Remember to provide direct, complete solutions when requested.""" if cheat_mode else
                      """Remember to guide students toward understanding without providing direct solutions."""
        }
        
        messages = [system_message, guidance_message] + [
            {"role": msg.role, "content": msg.content} for msg in request.messages
        ]
        
        response = client.chat.completions.create(
            model="gpt-4o-mini",  # Using the most capable model
            messages=messages,
            max_tokens=2000,  # Increased for complete solutions
            temperature=0.7,
            presence_penalty=0.6,
            frequency_penalty=0.3
        )

        reply = response.choices[0].message.content
        return {
            "response": reply,
            "hint_level": hint_level,
            "cheat_mode": cheat_mode,
            "assignment_id": assignment_id,
            "status": "success"
        }
    except Exception as e:
        logger.error(f"Error in /api/chat: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Route to serve the main page
@app.get("/")
async def read_root():
    return FileResponse('static/index.html')

# Route to serve the chat page
@app.get("/chat")
async def chat_page():
    return FileResponse('static/chat.html')

@app.post("/api/run-python")
async def run_python(code: dict):
    try:
        result = subprocess.run(
            ["python3", "-c", code["code"]],
            capture_output=True,
            text=True
        )
        return {"output": result.stdout or result.stderr}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")