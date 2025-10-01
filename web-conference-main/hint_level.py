from openai import OpenAI
import ast
from dotenv import load_dotenv
import os
from typing import List, Dict
import logging

load_dotenv()

client = OpenAI(
    api_key=os.environ.get("OPENAI_API_KEY"),
)

def identify_module(assignment_id: str, question: str, code: str) -> List[str]:
    # Mapping of assignment IDs to their respective modules (from Assignment Modules PDF)
    assignment_modules = {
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
        # Add other assignments as needed
    }
    
    possible_modules = assignment_modules.get(assignment_id, [])
    if not possible_modules:
        return []

    prompt = f"""
    Analyze this student's question and code to identify which of these {assignment_id} modules are relevant:
    {', '.join(possible_modules)}
    
    Student Question: "{question}"
    Student Code: "{code}"
    
    Return ONLY a comma-separated list of module names FROM THE ABOVE LIST. 
    If unsure, return the most likely 1-2 modules.
    """

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "system", "content": "You are a CS1 module analyzer."},
                      {"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=100
        )
        
        raw_response = response.choices[0].message.content.strip()
        identified = [m.strip() for m in raw_response.split(",")]
        
        # Validate modules are in allowed list
        valid_modules = [m for m in identified if m in possible_modules]
        
        return valid_modules if valid_modules else possible_modules[:1]  # Fallback to first module
        
    except Exception as e:
        return possible_modules[:1]  # Fallback to first module

def analyze_question_complexity(question_text: str, modules) -> int:

    prompt = f"""
    Analyze the complexity of the following question about {modules}. 
    Return a score: 
    1 - Beginner (simple syntax questions, basic concepts)
    2 - Intermediate (logic issues, partial understanding)
    3 - Advanced (optimization, efficiency, complex logic)

    Question: "{question_text}"
    
    Provide ONLY the score (1, 2, or 3).
    """

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "system", "content": "You are an AI teaching assistant."},
                  {"role": "user", "content": prompt}]
    )
    
    score = int(response.choices[0].message.content.strip())
    print(f"Question Complexity Score: {score}")
    return max(1, min(3, score))

def analyze_code_quality(student_code: str, modules) -> int:

    try:
        # Check if the code is valid Python
        ast.parse(student_code)  # SyntaxError if invalid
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

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "system", "content": "You are an AI teaching assistant."},
                  {"role": "user", "content": prompt}]
    )

    score = int(response.choices[0].message.content.strip())
    print(f"Code Quality Score: {score}")
    return max(1, min(3, score))

def determine_proficiency(question_text: str, student_code: str, assignment_id:str) -> int:
    modules = identify_module(assignment_id, question_text, student_code)
    print(f"Identified Modules: {modules}")
    question_score = analyze_question_complexity(question_text, modules)
    code_score = analyze_code_quality(student_code, modules)

    # Weighted combination: Give more weight to code correctness
    final_score = (question_score + 2 * code_score) // 3  # More weight on code analysis

    return max(1, min(3, final_score))  # Ensure between 1 and 3

def main():

    student_question = "How is weather?"
    student_code = "name = input("Enter your name: ")"

    hint_level = determine_proficiency(student_question, student_code, "HW1")
    print(f"Determined Hint Level: {hint_level}")

if __name__ == "__main__":
    main()
