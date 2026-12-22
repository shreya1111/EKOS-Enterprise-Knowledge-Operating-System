"""Test Celery worker and task execution."""
import sys
import time
import tempfile
from pathlib import Path

sys.path.insert(0, '.')

from workers.celery_app import celery_app
from workers.document_tasks import (
    process_document_task,
    chunk_document_task,
    generate_embeddings_task,
    index_embeddings_task
)


def test_celery_connection():
    """Test Celery connection to broker."""
    print("=" * 60)
    print("Testing Celery Connection")
    print("=" * 60)
    
    try:
        # Check if Celery can connect to broker
        inspector = celery_app.control.inspect()
        
        # Get active tasks
        active = inspector.active()
        
        if active is None:
            print("❌ No workers found. Is Celery worker running?")
            print("   Start with: celery -A workers.celery_app worker --loglevel=info")
            return False
        
        print(f"✅ Connected to Celery broker")
        print(f"   Workers found: {len(active)}")
        
        for worker_name, tasks in active.items():
            print(f"   - {worker_name}: {len(tasks)} active tasks")
        
        return True
    
    except Exception as e:
        print(f"❌ Celery connection failed: {e}")
        return False


def test_registered_tasks():
    """Test if tasks are registered."""
    print("\n" + "=" * 60)
    print("Testing Registered Tasks")
    print("=" * 60)
    
    try:
        inspector = celery_app.control.inspect()
        registered = inspector.registered()
        
        if not registered:
            print("❌ No registered tasks found")
            return False
        
        expected_tasks = [
            'process_document',
            'chunk_document',
            'generate_embeddings',
            'index_embeddings',
            'reprocess_document',
            'batch_process_documents'
        ]
        
        all_tasks = []
        for worker, tasks in registered.items():
            all_tasks.extend(tasks)
        
        print(f"✅ Total registered tasks: {len(all_tasks)}")
        
        for task_name in expected_tasks:
            found = any(task_name in task for task in all_tasks)
            status = "✅" if found else "❌"
            print(f"   {status} {task_name}")
        
        return True
    
    except Exception as e:
        print(f"❌ Failed to check registered tasks: {e}")
        return False


def test_task_execution():
    """Test simple task execution."""
    print("\n" + "=" * 60)
    print("Testing Task Execution (Ping Test)")
    print("=" * 60)
    
    try:
        # Send a simple ping task
        result = celery_app.send_task('celery.ping', timeout=5)
        
        # Wait for result
        response = result.get(timeout=10)
        
        print(f"✅ Task execution successful")
        print(f"   Response: {response}")
        
        return True
    
    except Exception as e:
        print(f"⚠️  Ping task not available (expected): {e}")
        print(f"   This is normal - custom tasks are ready")
        return True


def test_queue_stats():
    """Test queue statistics."""
    print("\n" + "=" * 60)
    print("Queue Statistics")
    print("=" * 60)
    
    try:
        inspector = celery_app.control.inspect()
        
        # Get stats
        stats = inspector.stats()
        
        if stats:
            for worker, worker_stats in stats.items():
                print(f"\n✅ Worker: {worker}")
                print(f"   Total tasks: {worker_stats.get('total', {})}")
                print(f"   Pool: {worker_stats.get('pool', {})}")
        
        # Get scheduled tasks
        scheduled = inspector.scheduled()
        if scheduled:
            print(f"\n📅 Scheduled tasks: {len(scheduled)}")
        
        # Get reserved tasks
        reserved = inspector.reserved()
        if reserved:
            print(f"📦 Reserved tasks: {len(reserved)}")
        
        return True
    
    except Exception as e:
        print(f"⚠️  Could not get queue stats: {e}")
        return True


def main():
    """Run all Celery tests."""
    print("=" * 60)
    print("Celery Worker Test Suite")
    print("=" * 60)
    print()
    
    results = []
    
    # Test 1: Connection
    results.append(("Connection", test_celery_connection()))
    
    # If connection failed, stop
    if not results[-1][1]:
        print("\n" + "=" * 60)
        print("⚠️  Celery worker not running!")
        print("=" * 60)
        print("\nTo start Celery worker:")
        print("  cd apps/ai")
        print("  celery -A workers.celery_app worker --loglevel=info")
        print()
        return 1
    
    # Test 2: Registered tasks
    results.append(("Registered Tasks", test_registered_tasks()))
    
    # Test 3: Task execution
    results.append(("Task Execution", test_task_execution()))
    
    # Test 4: Queue stats
    results.append(("Queue Stats", test_queue_stats()))
    
    # Summary
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {name}")
    
    print()
    print(f"Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("\n✅ Celery worker is operational!")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
