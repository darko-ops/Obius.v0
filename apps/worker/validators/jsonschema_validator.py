"""
Warp Validators and Supporting Components
"""

# ============================================================================
# apps/worker/validators/jsonschema_validator.py
# ============================================================================

import json
from jsonschema import Draft202012Validator, ValidationError
from typing import Tuple, List, Dict, Any

_registry = {}

def _load_schema(schema_id: str):
    """Load JSON schema from file"""
    if schema_id in _registry:
        return _registry[schema_id]
    
    # Extract filename from schema ID
    # e.g., "schema/product@1.1.0" -> "product@1.1.0.json"
    name = schema_id.split("/")[-1] + ".json"
    
    try:
        with open(f"apps/api/schemas/{name}", "r") as f:
            schema = json.load(f)
        validator = Draft202012Validator(schema)
        _registry[schema_id] = validator
        return validator
    except FileNotFoundError:
        # Return a minimal validator if schema file not found
        return Draft202012Validator({"type": "object"})


def validate_payload(schema_id: str, payload: dict) -> Tuple[Dict[str, int], List[Dict[str, Any]]]:
    """
    Validate payload against JSON schema.
    
    Returns:
        (summary, results) where summary has error/warning/info counts
        and results is list of validation findings
    """
    validator = _load_schema(schema_id)
    
    errors = []
    for error in sorted(validator.iter_errors(payload), key=str):
        errors.append({
            "path": list(error.path),
            "message": error.message,
            "validator": error.validator,
            "schema_path": list(error.schema_path)
        })
    
    # Convert to validation results format
    results = [
        {
            "rule_id": f"jsonschema:{e['validator']}",
            "severity": "error",
            "ok": False,
            "message": e["message"],
            "path": ".".join(str(p) for p in e["path"]) if e["path"] else "root"
        }
        for e in errors
    ]
    
    summary = {
        "errors": len(errors),
        "warnings": 0,
        "info": 0
    }
    
    return summary, results


# ============================================================================
# apps/worker/validators/rule_engine.py
# ============================================================================

import glob
import yaml
from typing import Dict, Any, List, Tuple
import re

class RuleEngine:
    """
    Lightweight rule engine for custom validation rules.
    
    Loads YAML rule definitions and evaluates them against payloads.
    """
    
    def __init__(self, rules_dir: str):
        self.rules = []
        self.rules_dir = rules_dir
        self._load_rules()
    
    def _load_rules(self):
        """Load all YAML rule files"""
        try:
            for path in glob.glob(f"{self.rules_dir}/*.yaml"):
                with open(path, "r") as f:
                    doc = yaml.safe_load(f)
                    if doc:
                        self.rules.append(doc)
        except Exception as e:
            print(f"Warning: Failed to load rules: {e}")
    
    def run(self, schema_id: str, payload: Dict[str, Any]) -> Tuple[Dict[str, int], List[Dict[str, Any]]]:
        """
        Run all applicable rules against a payload.
        
        Returns:
            (summary, results) with error/warning/info counts and findings
        """
        results = []
        errors = warnings = info = 0
        
        ctx = {
            "payload": payload,
            "schema_id": schema_id
        }
        
        for rule in self.rules:
            # Check if rule applies to this schema
            if "schema" in rule and rule["schema"] != schema_id:
                continue
            
            # Check conditional (when clause)
            when = rule.get("when")
            if when and not self._eval_condition(when, ctx):
                continue
            
            # Evaluate the check
            check = rule.get("check", "True")
            ok = self._eval_check(check, payload)
            
            result = {
                "rule_id": rule["id"],
                "severity": rule.get("severity", "info"),
                "ok": ok,
                "message": rule.get("message", "Rule check"),
                "field": rule.get("field")
            }
            
            results.append(result)
            
            if not ok:
                if result["severity"] == "error":
                    errors += 1
                elif result["severity"] == "warning":
                    warnings += 1
                else:
                    info += 1
        
        summary = {
            "errors": errors,
            "warnings": warnings,
            "info": info
        }
        
        return summary, results
    
    def _eval_condition(self, condition: str, ctx: Dict) -> bool:
        """
        Safely evaluate a condition expression.
        
        In production, use asteval or a proper safe expression evaluator.
        For MVP, we do simple string matching.
        """
        # Very basic implementation - just check schema match
        if "schema_id ==" in condition:
            schema = condition.split("==")[1].strip().strip('"\'')
            return ctx.get("schema_id") == schema
        return True
    
    def _eval_check(self, check: str, payload: Dict) -> bool:
        """
        Safely evaluate a check expression.
        
        For MVP, supports basic field checks like:
        - payload.price.amount > 0
        - payload.name is not None
        """
        try:
            # Simple field existence check
            if " is not None" in check:
                field = check.split(" is not None")[0].replace("payload.", "")
                return self._get_nested_field(payload, field) is not None
            
            # Simple > comparison
            if " > " in check:
                parts = check.split(" > ")
                field = parts[0].replace("payload.", "")
                value = float(parts[1])
                field_value = self._get_nested_field(payload, field)
                return field_value is not None and float(field_value) > value
            
            # Simple >= comparison  
            if " >= " in check:
                parts = check.split(" >= ")
                field = parts[0].replace("payload.", "")
                value = float(parts[1])
                field_value = self._get_nested_field(payload, field)
                return field_value is not None and float(field_value) >= value
            
            # Default to True if we can't parse
            return True
            
        except Exception:
            return True
    
    def _get_nested_field(self, data: Dict, path: str) -> Any:
        """Get nested field value using dot notation"""
        parts = path.split(".")
        current = data
        
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        
        return current


# ============================================================================
# Example Rule File: apps/api/rules/price.non_negative@0.1.0.yaml
# ============================================================================

EXAMPLE_PRICE_RULE = """
id: rule/price.non_negative@0.1.0
name: Price must be non-negative
description: Ensures that product prices are not negative values
schema: schema/product@1.1.0
severity: error
field: price.amount
check: payload.price.amount >= 0
message: Price amount must be non-negative
"""

# ============================================================================
# Example Rule File: apps/api/rules/name.required@0.1.0.yaml
# ============================================================================

EXAMPLE_NAME_RULE = """
id: rule/name.required@0.1.0
name: Name is required
description: Ensures products have a name
schema: schema/product@1.1.0
severity: error
field: name
check: payload.name is not None
message: Product name is required
"""

# ============================================================================
# Example Schema: apps/api/schemas/product@1.1.0.json
# ============================================================================

EXAMPLE_PRODUCT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://obius.io/schemas/product@1.1.0",
    "title": "Product",
    "type": "object",
    "required": ["name", "sku"],
    "properties": {
        "name": {
            "type": "string",
            "description": "Product name"
        },
        "sku": {
            "type": "string",
            "description": "Stock keeping unit"
        },
        "brand": {
            "type": "string",
            "description": "Brand name"
        },
        "price": {
            "type": "object",
            "required": ["amount", "currency"],
            "properties": {
                "amount": {
                    "type": "number",
                    "minimum": 0
                },
                "currency": {
                    "type": "string",
                    "pattern": "^[A-Z]{3}$"
                }
            }
        },
        "availability": {
            "type": "string",
            "enum": ["in_stock", "out_of_stock", "preorder", "discontinued", "unknown"]
        },
        "images": {
            "type": "array",
            "items": {
                "type": "string",
                "format": "uri"
            }
        },
        "specs": {
            "type": "object",
            "description": "Product specifications as key-value pairs"
        }
    }
}


# ============================================================================
# Helper function to create rule files
# ============================================================================

def create_example_rules():
    """Create example rule files in apps/api/rules/"""
    import os
    
    os.makedirs("apps/api/rules", exist_ok=True)
    
    with open("apps/api/rules/price.non_negative@0.1.0.yaml", "w") as f:
        f.write(EXAMPLE_PRICE_RULE)
    
    with open("apps/api/rules/name.required@0.1.0.yaml", "w") as f:
        f.write(EXAMPLE_NAME_RULE)
    
    print("✅ Created example rule files")


def create_example_schemas():
    """Create example schema files in apps/api/schemas/"""
    import os
    
    os.makedirs("apps/api/schemas", exist_ok=True)
    
    with open("apps/api/schemas/product@1.1.0.json", "w") as f:
        json.dump(EXAMPLE_PRODUCT_SCHEMA, f, indent=2)
    
    print("✅ Created example schema files")


if __name__ == "__main__":
    create_example_rules()
    create_example_schemas()