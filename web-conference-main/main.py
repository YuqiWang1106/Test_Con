from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse
from pydantic import BaseModel
from openai import OpenAI
from typing import List, Dict, Optional
from dotenv import load_dotenv
import os
import logging
import pdfplumber
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter
from pathlib import Path
import random
import ast
import json  # added for JSON parsing
from typing import Optional, Dict
import asyncio
from fastapi.responses import JSONResponse
import subprocess

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()
client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

# Enhanced Base Models
class GradeRequest(BaseModel):
    exercise_id: int
    student_answer: str
    correct_answer: str
    current_level: int
    attempts: int = 0
    
class GradeResponse(BaseModel):
    is_correct: bool
    next_level: int
    message: str
    attempts_remaining: int


class Exercise(BaseModel):
    question: str
    question_options: str
    correct_answer: str  
    explanation: str

class AdaptiveHintResult(BaseModel):
    hint: str
    exercise: Optional[Exercise] = None  # Only one problem instead of a list



class Message(BaseModel):
    role: str
    content: str


class StudentResponse(BaseModel):
    exercise_id: int
    answer: str

class ChatRequest(BaseModel):
    question: str
    code: Optional[str] = None
    assignment_id: str

# Document Processing
class Document:
    def __init__(self, page_content: str, metadata: dict = None):
        self.page_content = page_content
        self.metadata = metadata or {}

class ModuleAnalyzer:
    def __init__(self):
        self.assignment_modules = {
            "HW1": ["input()", "converting types", "print()", "f-string", 
                    "simple Calculation", "variable names", "sequential execution"],
            "HW2": ["input()", "converting types", "print()", "f-string", 
                    "formatting float values", "sqrt calculation"],
            "HW3": ["input()", "converting types", "print()", "f-string", "formatting float values",
                    "sqrt calculation", "if/else", "complex boolean expression", "sanitizing user input"],
            "HW4": ["input()", "converting types", "print()", "f-string", "formatting float values",
                    "sanitizing user input", "while loop"],
            "HW5": ["input()", "converting types", "print()", "f-string", "formatting float values",
                    "if/else", "randint()"],
        }

    def identify_module(self, assignment_id: str, question: str, code: str) -> List[str]:
        possible_modules = self.assignment_modules.get(assignment_id, [])
        if not possible_modules:
            return []

        prompt = f"""
You are analyzing a CS1 student's question and code to determine if it's related to specific course modules.

Available modules for {assignment_id}:
{', '.join(possible_modules)}

Student Question: "{question}"
Student Code: "{code}"

First, determine if the question is relevant to ANY of the listed modules.
Then:
- If the question is NOT related to any of the listed modules, respond with exactly "[]"
- If the question IS related, respond with only the relevant module names as a comma-separated list

Examples:
1. If question "How do I use print?" for modules ["input()", "print()", "if/else"]
   Response: "print()"

2. If question "What is recursion?" for modules ["input()", "print()", "if/else"]
   Response: "[]"

3. If question "How do I get user input and print it?" for modules ["input()", "print()", "if/else"]
   Response: "input(), print()"

Provide ONLY the response as specified above, no explanations or additional text.
"""

        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a CS1 instructor."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=100
            )
            
            raw_response = response.choices[0].message.content.strip()
            identified = [m.strip() for m in raw_response.split(",")]
            valid_modules = [m for m in identified if m in possible_modules]
            
            return valid_modules
            
        except Exception as e:
            logger.error(f"Error in identify_module: {e}")
            return possible_modules[:1]

    def analyze_question_complexity(self, question_text: str, modules) -> int:
        prompt = f"""
Analyze the complexity of the following question about {modules}. 
Return a score: 
1 - Beginner (simple syntax questions, basic concepts)
2 - Intermediate (logic issues, partial understanding)
3 - Advanced (optimization, efficiency, complex logic)

Question: "{question_text}"

Provide ONLY the score (1, 2, or 3).
"""

        try:
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": "You are an AI teaching assistant."},
                    {"role": "user", "content": prompt}
                ]
            )
            
            score = int(response.choices[0].message.content.strip())
            return max(1, min(3, score))
        except Exception as e:
            logger.error(f"Error in analyze_question_complexity: {e}")
            return 1

    def analyze_code_quality(self, student_code: str, modules) -> int:
        try:
            ast.parse(student_code)
        except SyntaxError:
            return 1

        prompt = f"""
Analyze the following Python code about {modules} and assess its quality. 
Return a score:
1 - Beginner (syntax errors, very incomplete)
2 - Intermediate (logical errors, incomplete solutions)
3 - Advanced (mostly correct but may need optimization)

Code:
{student_code}

Provide ONLY the score (1, 2, or 3).
"""

        try:
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": "You are an AI teaching assistant."},
                    {"role": "user", "content": prompt}
                ]
            )
            
            score = int(response.choices[0].message.content.strip())
            return max(1, min(3, score))
        except Exception as e:
            logger.error(f"Error in analyze_code_quality: {e}")
            return 1

    def determine_proficiency(self, question_text: str, student_code: str, assignment_id: str) -> tuple:
        modules = self.identify_module(assignment_id, question_text, student_code)
        print("modules:", modules)
        if not modules:
            return None, []
            
        question_score = self.analyze_question_complexity(question_text, modules)
        code_score = self.analyze_code_quality(student_code, modules)
        
        final_score = (question_score + 2 * code_score) // 3
        return max(1, min(3, final_score)), modules

class DocumentProcessor:
    def __init__(self):
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len,
        )
        self.embeddings = OpenAIEmbeddings()
        self.vector_store = None
        self.document_contents = {}

    def process_pdf(self, pdf_path: str) -> str:
        with pdfplumber.open(pdf_path) as pdf:
            return "\n".join(page.extract_text() for page in pdf.pages)

    def process_txt(self, txt_path: str) -> str:
        with open(txt_path, 'r', encoding='utf-8') as file:
            return file.read()

    def process_files(self):
        assignments_path = "static/assignments"
        lectures_path = "static/lectures"
        supported_extensions = {'.pdf': self.process_pdf, '.txt': self.process_txt}
        documents = []

        for base_path in [assignments_path, lectures_path]:
            doc_type = "assignment" if "assignments" in base_path else "lecture"
            directory = Path(base_path)
          
            if not directory.exists():
                logger.warning(f"Directory not found: {base_path}")
                continue

            for file_path in directory.rglob('*'):
                if file_path.suffix.lower() in supported_extensions:
                    try:
                        content = supported_extensions[file_path.suffix.lower()](str(file_path))
                        self.document_contents[file_path.name] = content
                        chunks = self.text_splitter.split_text(content)
                        documents.extend([
                            Document(
                                page_content=chunk,
                                metadata={
                                    "source": file_path.name,
                                    "type": doc_type,
                                    "chunk_index": i
                                }
                            ) for i, chunk in enumerate(chunks)
                        ])
                        logger.info(f"Processed {doc_type}: {file_path.name}")
                    except Exception as e:
                        logger.error(f"Error processing {file_path.name}: {e}")

        if documents:
            texts = [doc.page_content for doc in documents]
            metadatas = [doc.metadata for doc in documents]
            self.vector_store = FAISS.from_texts(texts, self.embeddings, metadatas=metadatas)
            logger.info("Vector store created successfully")

    def get_relevant_context(self, query: str, k: int = 3) -> Dict[str, Dict]:
        if not self.vector_store:
            raise ValueError("Vector store not initialized")
      
        docs = self.vector_store.similarity_search(query, k=k)
        grouped_context = {"assignments": {}, "lectures": {}}
      
        for doc in docs:
            doc_type = "assignments" if doc.metadata["type"] == "assignment" else "lectures"
            source = doc.metadata["source"]
            if source not in grouped_context[doc_type]:
                grouped_context[doc_type][source] = []
            grouped_context[doc_type][source].append(doc.page_content)
      
        return {
            doc_type: {source: "\n".join(contexts)
                       for source, contexts in sources.items()}
            for doc_type, sources in grouped_context.items()
            if sources
        }

class AdaptiveHintSystem:
    def __init__(self, doc_processor: DocumentProcessor):
        self.doc_processor = doc_processor

    def generate_prompts(self, hint_level: int, modules: List[str],
                         context: Dict[str, Dict], question: str = None) -> str:
        context_str = self._format_contexts(context)
      
        if hint_level == 1:
            return f"""You are a teaching assistant helping a student who needs review.
Using the following course materials:
{context_str}

1. Provide a clear summary of key concepts related to {', '.join(modules)}.
2. Find or generate 1 multiple choice practice problem with its options from the course materials 
{context_str} that reinforce these key concepts. 
3. For each problem, include a detailed explanation of the solution.

Return a valid JSON object with the structure:
{{
    "hint": "string (summary of key concepts)",
    "exercise": {{
        "question": "string",
        "question_options": {{"A": "string","B": "string","C": "string","D": "string"}} a string in JSON format,
        "correct_answer": "A/B/C/D",
        "explanation": "string"
    }}
}}

Ensure that the JSON is valid."""
        elif hint_level == 2:
            return f"""You are a teaching assistant generating a quiz.
Using the following course materials:
{context_str}

Generate 1 moderately challenging multiple choice problems about {', '.join(modules)}.

Questions should test understanding.

Return a valid JSON object with the structure:
{{
    "hint": "string (summary of key concepts)",
    "exercise": {{
        "question": "string",
        "question_options": {{"A": "string","B": "string","C": "string","D": "string"}} a string in JSON format,
        "correct_answer": "A/B/C/D",
        "explanation": "string"
    }}
}}

Ensure that the JSON is valid."""
        else:  # hint_level == 3
            return f"""You are a teaching assistant providing hints.
Context from course materials:
{context_str}

For this question: {question}

Provide a helpful hint that:
1. Guides the student toward the solution without giving it away.
2. References course materials when relevant.
3. Encourages critical thinking."""

    
    def process_request(self, hint_level: int, modules: List[str],
                    question: str = None, previous_responses: List[StudentResponse] = None) -> AdaptiveHintResult:
        # Get relevant context for modules
        module_contexts = {}
        for module in modules:
            contexts = self.doc_processor.get_relevant_context(f"content about {module}")
            module_contexts.update(contexts)

        # Generate the prompt
        prompt = self.generate_prompts(hint_level, modules, module_contexts, question)

        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": question if question else "Please provide the requested content."}
        ]

        # Use the beta parsing method with the AdaptiveHintResult BaseModel
        parsed_response = client.beta.chat.completions.parse(
            model="gpt-4o",
            messages=messages,
            temperature=0.7,
            response_format=AdaptiveHintResult
        )
        #print("parsed_response:", parsed_response)
        # Access the actual parsed result
        result = parsed_response.choices[0].message.parsed

        # # If context_used wasn't provided in the response, set it based on module_contexts
        # if result.context_used is None:
        #     result.context_used = bool(module_contexts)
        
        return result


    def _format_contexts(self, contexts: Dict[str, Dict]) -> str:
        formatted = []
        for doc_type, sources in contexts.items():
            for source, content in sources.items():
                formatted.append(f"From {source}:\n{content}")
        return "\n\n".join(formatted)

def standardize_question_options(question_options: str) -> str:
    """
    Standardize question options to a JSON dictionary format.
    Input can be either:
    1. A JSON-like string: {"A": "option1", "B": "option2", ...}
    2. A slash format: "/A/ option1 /B/ option2 ..."
    
    Returns:
    JSON string in format {"A": "option1", "B": "option2", ...}
    """
    import json
    import re
    
    # If the input is None or empty, return None
    if not question_options:
        return None
        
    try:
        # First try to parse as JSON
        options_dict = json.loads(question_options)
        # If successful and in correct format, return the original string
        if isinstance(options_dict, dict):
            return question_options
    except json.JSONDecodeError:
        # If not valid JSON, check if it's in slash format
        if '/A/' in question_options:
            # Split by slash format pattern
            pattern = r'/([A-D])/\s*([^/]+)(?=/|$)'
            matches = re.findall(pattern, question_options)
            
            if matches:
                # Create dictionary from matches
                options_dict = {
                    letter: text.strip()
                    for letter, text in matches
                }
                
                # Convert back to JSON string
                return json.dumps(options_dict, ensure_ascii=False)
                
    # If we can't parse it in any format, return original
    return question_options

def create_system_prompt(contexts: Dict[str, Dict]) -> str:
    """Create system prompt for normal chat mode"""
    context_blocks = []
    for doc_type, sources in contexts.items():
        if sources:
            context_blocks.append(f"From {doc_type}:")
            for source, content in sources.items():
                context_blocks.append(f"[{source}]:\n{content}")
    
    context_str = "\n\n".join(context_blocks)
    
    return f"""You are a teaching assistant for CSCI Computer Science 1. 
Your goal is to help students learn and understand the material.

Use the following relevant context from course materials to inform your response:

{context_str}

Provide clear, helpful explanations that:
1. Address the student's question directly
2. Reference course materials when relevant
3. Encourage understanding rather than just giving answers
4. Use examples when appropriate
"""

# Initialize processors
doc_processor = DocumentProcessor()
hint_system = AdaptiveHintSystem(doc_processor)
module_analyzer = ModuleAnalyzer()

# Process files at startup
try:
    doc_processor.process_files()
    logger.info("Course materials processed successfully")
except Exception as e:
    logger.error(f"Error processing course materials: {e}")

# Global state management (you might want to use a proper state management solution in production)
class SessionState:
    def __init__(self):
        self.current_level = 1
        self.current_attempts = 0
        self.max_attempts = 2
        self.exercises = {}  # Store current exercises

    def reset_attempts(self):
        self.current_attempts = 0

    def increment_attempts(self):
        self.current_attempts += 1
        return self.current_attempts

    def set_level(self, level: int):
        self.current_level = level
        self.reset_attempts()

    def store_exercise(self, exercise_id: int, exercise_data: dict):
        self.exercises[exercise_id] = exercise_data

    def get_exercise(self, exercise_id: int):
        return self.exercises.get(exercise_id)

# Initialize session state
session_state = SessionState()

@app.post("/api/submit_response")
async def submit_response(response: StudentResponse) -> JSONResponse:
    try:
        # Get the exercise from session state
        exercise = session_state.get_exercise(response.exercise_id)
        if not exercise:
            raise HTTPException(status_code=404, detail="Exercise not found")

        # Increment attempt counter
        current_attempts = session_state.increment_attempts()
        attempts_remaining = session_state.max_attempts - current_attempts

        print("current_attempts:", current_attempts)
        print("attempts_remaining:", attempts_remaining)

        # Check if the answer is correct
        is_correct = response.answer.strip().lower() == exercise["correct_answer"].strip().lower()
        current_level = session_state.current_level

        print("is_correct:", is_correct)
        print("current_level:", current_level)

        # Determine next level and message based on result
        if is_correct:
            # If correct, progress to next level
            next_level = min(current_level + 1, 3)
            message = "Correct! "
            if next_level > current_level:
                message += f"Moving to level {next_level}."
            else:
                message += "You've reached the highest level."
            session_state.set_level(next_level)
        else:
            # If incorrect, handle based on current level and attempts
            if current_attempts >= session_state.max_attempts:
                if current_level == 2:
                    # Drop back to level 1 if failing level 2
                    next_level = 1
                    message = "Maximum attempts reached. Let's review the basics."
                else:
                    # Stay at current level but generate new exercise
                    next_level = current_level
                    message = "Maximum attempts reached. Let's try a different exercise."
                session_state.set_level(next_level)
            else:
                next_level = current_level
                message = f"Incorrect. You have {attempts_remaining} attempt(s) remaining."

        # Prepare response
        grade_response = GradeResponse(
            is_correct=is_correct,
            next_level=next_level,
            message=message,
            attempts_remaining=attempts_remaining
        )

        # If we need to generate new exercises, do it here
        if is_correct or current_attempts >= session_state.max_attempts:
            if next_level == 3:
                # For level 3, don't generate new exercises, just return feedback
                response = hint_system.process_request(
                    hint_level=next_level,
                    modules=exercise['modules'], 
                    question=exercise['question']
                )
                return JSONResponse(content={
                    **grade_response.dict(),
                    'message': response.hint
                })
            else:
                # Generate new exercise for next level
                hint_response = hint_system.process_request(
                    hint_level=next_level,
                    modules=exercise['modules'],  # Pass the current modules
                    question=exercise['question']  # Pass the current question
                )
                print("new_exercise:", hint_response.exercise)

                
                
                # Store new exercise in session state
                new_exercise_id = len(session_state.exercises) + 1
                session_state.store_exercise(new_exercise_id, {
                    'question': hint_response.exercise.question,
                    'correct_answer': hint_response.exercise.correct_answer,
                    'modules': exercise['modules']
                })
                
                # Add new exercise to response
                return JSONResponse(content={
                    **grade_response.dict(),
                    'new_exercise': {
                        'exercise_id': new_exercise_id,
                        'question': hint_response.exercise.question,
                        'question_options': standardize_question_options(hint_response.exercise.question_options)
                    }
                })

        return JSONResponse(content=grade_response.dict())

    except Exception as e:
        logger.error(f"Error in submit_response: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat")
async def chat(request: ChatRequest):
    try:
        # Determine hint level and modules based on the request
        hint_level, identified_modules = module_analyzer.determine_proficiency(
            request.question,
            request.code or "",
            request.assignment_id
        )

        # Store the determined level in session state
        session_state.set_level(hint_level)
        
        # If no modules identified, fall back to normal chat mode
        if not identified_modules:
            logger.info(f"No modules identified for assignment {request.assignment_id}, falling back to normal chat")
            contexts = doc_processor.get_relevant_context(request.question)
            system_message = Message(role="system", content=create_system_prompt(contexts))
            user_message = Message(role="user", content=request.question)
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[system_message.dict(), user_message.dict()],
                max_tokens=2000,
                temperature=0.7
            )
            assistant_message = Message(role="assistant", content=response.choices[0].message.content)
            return {
                "messages": [user_message.dict(), assistant_message.dict()],
                "hint_level": None,
                "modules": [],
                "mode": "normal_chat",
                "status": "success"
            }
        
        # Use adaptive hint system with determined level and modules
        logger.info(f"Using hint level {hint_level} for modules {identified_modules}")
        hint_response = hint_system.process_request(
            hint_level=hint_level,
            modules=identified_modules,
            question=request.question
        )
        print("hint:", hint_response.hint)
        print("exercise:", hint_response.exercise)
        hint_response.exercise.question_options = standardize_question_options(hint_response.exercise.question_options)
        assistant_message = Message(role="assistant", content=hint_response.hint)
        result = {
            "messages": [Message(role="user", content=request.question).dict(), assistant_message.dict()],
            "exercise": hint_response.exercise,
            "hint_level": hint_level,
            "modules": identified_modules,
            "mode": "adaptive_hint",
            "status": "success"
        }
        if hint_response.exercise:
            exercise_id = len(session_state.exercises) + 1
            session_state.store_exercise(exercise_id, {
                'question': hint_response.exercise.question,
                'correct_answer': hint_response.exercise.correct_answer,
                'modules': identified_modules
            })
            
            # Add exercise_id to the exercise in the response

            result['exercise_id'] = exercise_id
            
            #result['exercises']['exercise_id'] = exercise_id
        print("result:", result)
        return result

    except Exception as e:
        logger.error(f"Error in /api/chat: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/submit_response")
async def submit_response(response: StudentResponse):
    # In a real implementation, you might validate the student's answer against the stored exercise answer.
    logger.info(f"Student response received: {response}")
    return {"status": "success", "message": "Response received"}

@app.get("/")
async def read_root():
    return FileResponse('static/index.html')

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

app.mount("/static", StaticFiles(directory="static"), name="static")

