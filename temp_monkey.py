import incident_bp
import traceback
import sys

# Monkey-patch the reassign function to catch and log errors
original_reassign = incident_bp.reassign_incident

def patched_reassign(iid):
    try:
        return original_reassign(iid)
    except Exception as e:
        with open('reassign_error.log', 'a', encoding='utf-8') as f:
            f.write(f'=== Error at {__import__("datetime").datetime.now()} ===\n')
            f.write(f'Error: {str(e)}\n')
            f.write(f'Traceback: {traceback.format_exc()}\n')
            f.write('\n')
        raise

incident_bp.reassign_incident = patched_reassign

# Also patch assign_unit
original_assign = incident_bp.assign_unit
def patched_assign(iid):
    try:
        return original_assign(iid)
    except Exception as e:
        with open('reassign_error.log', 'a', encoding='utf-8') as f:
            f.write(f'=== Error in assign_unit at {__import__("datetime").datetime.now()} ===\n')
            f.write(f'Error: {str(e)}\n')
            f.write(f'Traceback: {traceback.format_exc()}\n')
            f.write('\n')
        raise

incident_bp.assign_unit = patched_assign

# Also patch incident_detail
original_detail = incident_bp.incident_detail
def patched_detail(iid):
    try:
        return original_detail(iid)
    except Exception as e:
        with open('reassign_error.log', 'a', encoding='utf-8') as f:
            f.write(f'=== Error in incident_detail at {__import__("datetime").datetime.now()} ===\n')
            f.write(f'Error: {str(e)}\n')
            f.write(f'Traceback: {traceback.format_exc()}\n')
            f.write('\n')
        raise

incident_bp.incident_detail = patched_detail

print('Monkey patches applied')
