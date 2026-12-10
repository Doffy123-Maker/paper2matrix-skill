"""Check the response shape and numeric evidence for a Paper-to-Matrix result."""
import argparse
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re

NUMBER=r"[-+−]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?%?"
IN_LINE=re.compile(r"(?<![\w.])"+NUMBER+r"(?![\w.%])")


def formatted_number(text):
    if not isinstance(text,str) or re.fullmatch(NUMBER,text.strip()) is None:
        return None
    try:
        val=Decimal(text.strip().rstrip("%").replace("−","-").replace(",",""))
        return val if val.is_finite() else None
    except InvalidOperation:
        return None


def check(payload):
    source,answer=payload["context"],payload["answer"]
    if not isinstance(answer,dict) or set(answer)!={"value","lines"}:
        return "Expected exactly the value and lines keys."
    value,lines=answer["value"],answer["lines"]
    if not isinstance(lines,list) or any(not isinstance(key,str) or key not in source for key in lines):
        return "Use existing evidence identifiers only."
    if value is None:
        return None if not lines else "A null answer must use an empty line array."
    score=formatted_number(value)
    if score is None or not lines:
        return "A non-null value must be numeric and cite at least one line."
    if not any(formatted_number(match[0])==score for key in lines for match in IN_LINE.finditer(source[key])):
        return "The cited lines do not contain the proposed number."
    return None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case",type=Path,help="JSON file containing context and answer")
    args=parser.parse_args()
    problem=check(json.loads(args.case.read_text()))
    if problem:
        parser.exit(1,problem+"\n")
    print("Valid answer and numeric citation.")


if __name__=="__main__":
    main()
