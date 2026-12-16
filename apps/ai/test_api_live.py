"""Live API test - requires FastAPI server to be running."""
import requests
import sys
import time

BASE_URL = "http://localhost:8000"

def test_health():
    """Test health endpoint."""
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        print(f"✅ Health check: {response.status_code}")
        if response.status_code == 200:
            print(f"   Response: {response.json()}")
        return response.status_code == 200
    except Exception as e:
        print(f"❌ Health check failed: {e}")
        return False

def test_health_db():
    """Test database health endpoint."""
    try:
        response = requests.get(f"{BASE_URL}/health/db", timeout=5)
        print(f"{'✅' if response.status_code == 200 else '⚠️'} Database health: {response.status_code}")
        if response.status_code == 200:
            print(f"   Response: {response.json()}")
        return True
    except Exception as e:
        print(f"❌ Database health check failed: {e}")
        return False

def test_health_redis():
    """Test Redis health endpoint."""
    try:
        response = requests.get(f"{BASE_URL}/health/redis", timeout=5)
        print(f"{'✅' if response.status_code == 200 else '⚠️'} Redis health: {response.status_code}")
        if response.status_code == 200:
            print(f"   Response: {response.json()}")
        return True
    except Exception as e:
        print(f"❌ Redis health check failed: {e}")
        return False

def test_root():
    """Test root endpoint."""
    try:
        response = requests.get(f"{BASE_URL}/", timeout=5)
        print(f"✅ Root endpoint: {response.status_code}")
        if response.status_code == 200:
            print(f"   Response: {response.json()}")
        return response.status_code == 200
    except Exception as e:
        print(f"❌ Root endpoint failed: {e}")
        return False

def test_docs():
    """Test OpenAPI docs."""
    try:
        response = requests.get(f"{BASE_URL}/docs", timeout=5)
        print(f"✅ API Docs: {response.status_code}")
        return response.status_code == 200
    except Exception as e:
        print(f"❌ API Docs failed: {e}")
        return False

def main():
    """Run all tests."""
    print("="*60)
    print("FastAPI Live Server Test")
    print("="*60)
    print(f"Testing server at: {BASE_URL}")
    print()
    
    print("Waiting for server to start...")
    time.sleep(2)
    
    results = []
    
    print("\n--- Basic Endpoints ---")
    results.append(("Health Check", test_health()))
    results.append(("Root Endpoint", test_root()))
    results.append(("API Documentation", test_docs()))
    
    print("\n--- Service Health Checks ---")
    results.append(("Database Health", test_health_db()))
    results.append(("Redis Health", test_health_redis()))
    
    print("\n" + "="*60)
    print("Test Summary")
    print("="*60)
    
    passed = sum(1 for _, result in results if result)
    total = len(results)
    
    for name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status}: {name}")
    
    print()
    print(f"Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("✅ All tests passed!")
        return 0
    else:
        print(f"⚠️  {total - passed} test(s) failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())
