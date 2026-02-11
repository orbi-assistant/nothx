"""Tests for thread-safe RateLimiter."""

import pytest
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from nothx.errors import RateLimiter


class TestRateLimiterThreadSafety:
    """Test thread safety of the RateLimiter class."""

    def test_concurrent_acquire(self):
        """Test that concurrent acquire calls are thread-safe."""
        # Create a rate limiter with 5 tokens per second, burst of 10
        limiter = RateLimiter(requests_per_second=5.0, burst_size=10)
        
        # Track successful acquisitions
        success_count = 0
        success_lock = threading.Lock()
        
        def try_acquire():
            """Try to acquire a token and count successes."""
            nonlocal success_count
            if limiter.acquire(timeout=0.1):
                with success_lock:
                    success_count += 1
                return True
            return False
        
        # Run 20 threads trying to acquire tokens
        with ThreadPoolExecutor(max_workers=20) as executor:
            futures = [executor.submit(try_acquire) for _ in range(20)]
            
            # Wait for all to complete
            for future in as_completed(futures):
                future.result()
        
        # We should have exactly 10 successes (the burst size)
        # since we're trying to acquire 20 tokens immediately
        assert success_count == 10

    def test_concurrent_try_acquire(self):
        """Test that concurrent try_acquire calls are thread-safe."""
        limiter = RateLimiter(requests_per_second=1.0, burst_size=5)
        
        # Track successful acquisitions
        success_count = 0
        success_lock = threading.Lock()
        
        def attempt_acquire():
            """Attempt to acquire a token."""
            if limiter.try_acquire():
                with success_lock:
                    nonlocal success_count
                    success_count += 1
                return True
            return False
        
        # Run 10 threads trying to acquire tokens
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(attempt_acquire) for _ in range(10)]
            
            # Wait for all to complete
            for future in as_completed(futures):
                future.result()
        
        # We should have exactly 5 successes (the burst size)
        assert success_count == 5

    def test_token_refill_thread_safety(self):
        """Test that token refill is thread-safe during concurrent access."""
        # Very low rate to test refill logic
        limiter = RateLimiter(requests_per_second=10.0, burst_size=1)
        
        # Use up the initial token
        assert limiter.try_acquire() is True
        assert limiter.try_acquire() is False
        
        # Track acquisitions over time
        acquisitions = []
        acquisitions_lock = threading.Lock()
        
        def acquire_over_time():
            """Try to acquire tokens over a period of time."""
            for _ in range(5):
                time.sleep(0.15)  # Wait for ~1.5 tokens to regenerate
                if limiter.try_acquire():
                    with acquisitions_lock:
                        acquisitions.append(time.time())
        
        # Run multiple threads
        threads = []
        for _ in range(3):
            thread = threading.Thread(target=acquire_over_time)
            threads.append(thread)
            thread.start()
        
        # Wait for all threads
        for thread in threads:
            thread.join()
        
        # We should have acquired some tokens, but not more than
        # what the rate limit allows
        assert len(acquisitions) > 0
        assert len(acquisitions) <= 15  # 3 threads * 5 attempts each

    def test_no_double_spend(self):
        """Test that tokens cannot be double-spent in race conditions."""
        limiter = RateLimiter(requests_per_second=0.1, burst_size=1)
        
        results = []
        results_lock = threading.Lock()
        
        # Barrier to ensure threads start at the same time
        barrier = threading.Barrier(2)
        
        def compete_for_token():
            """Try to acquire the single token."""
            barrier.wait()  # Synchronize start
            result = limiter.try_acquire()
            with results_lock:
                results.append(result)
        
        # Create two threads that will compete for the same token
        thread1 = threading.Thread(target=compete_for_token)
        thread2 = threading.Thread(target=compete_for_token)
        
        thread1.start()
        thread2.start()
        
        thread1.join()
        thread2.join()
        
        # Exactly one thread should have gotten the token
        assert results.count(True) == 1
        assert results.count(False) == 1

    def test_stress_test(self):
        """Stress test with many threads and high contention."""
        limiter = RateLimiter(requests_per_second=100.0, burst_size=50)
        
        # Track metrics
        successes = 0
        failures = 0
        errors = 0
        metrics_lock = threading.Lock()
        
        def stress_acquire():
            """Repeatedly try to acquire tokens."""
            nonlocal successes, failures, errors
            try:
                for _ in range(10):
                    if limiter.try_acquire():
                        with metrics_lock:
                            successes += 1
                    else:
                        with metrics_lock:
                            failures += 1
                    # Small random delay to increase contention variety
                    time.sleep(0.001)
            except Exception:
                with metrics_lock:
                    errors += 1
        
        # Run many threads
        with ThreadPoolExecutor(max_workers=50) as executor:
            futures = [executor.submit(stress_acquire) for _ in range(50)]
            
            # Wait for all to complete
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception:
                    pass
        
        # Should have no errors
        assert errors == 0
        
        # Should have some successes (at least the burst size)
        assert successes >= 50
        
        # Total attempts should match
        assert successes + failures == 500  # 50 threads * 10 attempts each

    def test_acquire_timeout_thread_safety(self):
        """Test that acquire with timeout is thread-safe."""
        # Create limiter with no tokens available
        limiter = RateLimiter(requests_per_second=0.1, burst_size=1)
        limiter.try_acquire()  # Use the only token
        
        timeouts = 0
        timeouts_lock = threading.Lock()
        
        def acquire_with_timeout():
            """Try to acquire with a short timeout."""
            if not limiter.acquire(timeout=0.05):
                with timeouts_lock:
                    nonlocal timeouts
                    timeouts += 1
        
        # Multiple threads trying to acquire should all timeout
        threads = []
        for _ in range(5):
            thread = threading.Thread(target=acquire_with_timeout)
            threads.append(thread)
            thread.start()
        
        for thread in threads:
            thread.join()
        
        # All threads should have timed out
        assert timeouts == 5