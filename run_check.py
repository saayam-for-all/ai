"""Run onboarding_check.py on current dev without editing any file.

dev reads keys from AWS (#237); the check script still expects the old names.
This hands dev the Groq key from .env, in memory only.
Run from the repo root:  python run_check.py   (or  python run_check.py -i )
"""
import os
import runpy
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.getcwd())

from dotenv import dotenv_values
import utils.client as C

key = dotenv_values(".env").get("GROQ_API_KEY")
C._load_keys = lambda: (key, None)   # Groq only, so no silent Gemini fallback
C._use_groq = True                   # the old names the script looks for
C.client = True

sys.argv = ["onboarding_check.py", *sys.argv[1:]]
runpy.run_path("onboarding_check.py", run_name="__main__")
