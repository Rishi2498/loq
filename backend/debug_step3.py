#!/usr/bin/env python
"""Step 3: Trace the full runtime workflow after reviewer completion"""

import sys
sys.path.insert(0, r'C:\Users\rishikesh\loqai\backend')

# Patch the execution_controller to add debug logging
import collaboration.execution_controller as ec_module
original_workflow_loop = ec_module.ExecutionController._workflow_loop

def debug_workflow_loop(self):
    """Instrument the workflow loop to trace agent order and state."""
    
    # Call the original method but with debug output
    # We'll trace by checking state between iterations
    
    result = original_workflow_loop(self)
    
    # After the loop completes, print the final state
    final_state = self.state_manager.state
    print(f"\n=== WORKFLOW LOOP TERMINATED ===")
    print(f"Final state status: {final_state.status!r}")
    print(f"Final recovery_agent: {final_state.metadata.get('recovery_agent')!r}")
    print(f"Final needs_fix: {final_state.metadata.get('needs_fix')!r}")
    print(f"Final current_agent: {getattr(final_state, 'current_agent', 'N/A')!r}")
    print(f"Workflow history (last 5): {final_state.workflow_history[-5:] if final_state.workflow_history else []!r}")
    
    # Print the full agent execution order from history
    all_history = []
    for entry in self.state_manager._history:
        if hasattr(entry, 'workflow_history'):
            all_history.extend(entry.workflow_history)
    print(f"Total agents executed: {len(all_history)}")
    for i, entry in enumerate(all_history):
        agent = entry.get('agent', 'N/A')
        status = entry.get('status', 'N/A')
        print(f"  {i+1}. {agent}: {status}")
    
    return result

# Apply the patch
ec_module.ExecutionController._workflow_loop = debug_workflow_loop

# Now run the workflow router tests to see the instrumentation
print("=" * 60)
print("Running workflow router tests with instrumentation")
print("=" * 60)

import pytest
import sys

# Run the tests
exit_code = pytest.main([
    'tests/test_workflow_router.py',
    'tests/test_task_scheduler.py',
    '-v'
])

print(f"\n{'='*60}")
print(f"Tests completed with exit code: {exit_code}")
print(f"{'='*60}")

sys.exit(exit_code)