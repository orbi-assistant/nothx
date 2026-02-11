"""Tests for retry module."""

import time
import pytest
from unittest.mock import Mock, patch

from nothx.retry import exponential_backoff_retry, is_retriable_http_error


class TestExponentialBackoffRetry:
    """Test exponential backoff retry functionality."""
    
    def test_successful_first_attempt(self):
        """Test function succeeds on first attempt."""
        mock_func = Mock(return_value="success")
        
        result = exponential_backoff_retry(mock_func, max_retries=3)
        
        assert result == "success"
        assert mock_func.call_count == 1
    
    def test_retry_on_exception(self):
        """Test function retries on exception then succeeds."""
        mock_func = Mock(side_effect=[Exception("error 1"), Exception("error 2"), "success"])
        
        with patch('time.sleep'):  # Mock sleep to speed up test
            result = exponential_backoff_retry(mock_func, max_retries=3, initial_delay=0.1)
        
        assert result == "success"
        assert mock_func.call_count == 3
    
    def test_all_retries_fail(self):
        """Test function raises last exception when all retries fail."""
        mock_func = Mock(side_effect=Exception("persistent error"))
        
        with patch('time.sleep'):  # Mock sleep to speed up test
            with pytest.raises(Exception, match="persistent error"):
                exponential_backoff_retry(mock_func, max_retries=2, initial_delay=0.1)
        
        assert mock_func.call_count == 3  # Initial + 2 retries
    
    def test_exponential_delay(self):
        """Test exponential backoff increases delay between retries."""
        mock_func = Mock(side_effect=[Exception("error"), Exception("error"), "success"])
        sleep_mock = Mock()
        
        with patch('time.sleep', sleep_mock):
            with patch('random.random', return_value=0.5):  # Fixed random for predictable jitter
                result = exponential_backoff_retry(
                    mock_func,
                    max_retries=2,
                    initial_delay=1.0,
                    exponential_base=2.0,
                    jitter=True
                )
        
        assert result == "success"
        assert sleep_mock.call_count == 2
        
        # Check delays are increasing (with jitter factor of 0.5 + 0.5 = 1.0)
        first_delay = sleep_mock.call_args_list[0][0][0]
        second_delay = sleep_mock.call_args_list[1][0][0]
        
        assert first_delay == pytest.approx(1.0, rel=0.1)  # 1.0 * 1.0
        assert second_delay == pytest.approx(2.0, rel=0.1)  # 2.0 * 1.0
    
    def test_max_delay_cap(self):
        """Test delay is capped at max_delay."""
        mock_func = Mock(side_effect=[Exception("error")] * 5 + ["success"])
        sleep_mock = Mock()
        
        with patch('time.sleep', sleep_mock):
            with patch('random.random', return_value=0):  # No jitter
                result = exponential_backoff_retry(
                    mock_func,
                    max_retries=5,
                    initial_delay=1.0,
                    max_delay=5.0,
                    exponential_base=10.0,  # Would exceed max_delay quickly
                    jitter=False
                )
        
        assert result == "success"
        
        # Check that later delays are capped at max_delay
        for call_args in sleep_mock.call_args_list[2:]:
            delay = call_args[0][0]
            assert delay == 5.0
    
    def test_only_retriable_exceptions(self):
        """Test only specified exceptions trigger retry."""
        
        class RetriableError(Exception):
            pass
        
        class NonRetriableError(Exception):
            pass
        
        # Should not retry NonRetriableError
        mock_func = Mock(side_effect=NonRetriableError("not retriable"))
        
        with pytest.raises(NonRetriableError):
            exponential_backoff_retry(
                mock_func,
                max_retries=3,
                retriable_exceptions=(RetriableError,)
            )
        
        assert mock_func.call_count == 1  # No retries
        
        # Should retry RetriableError
        mock_func2 = Mock(side_effect=[RetriableError("retriable"), "success"])
        
        with patch('time.sleep'):
            result = exponential_backoff_retry(
                mock_func2,
                max_retries=3,
                retriable_exceptions=(RetriableError,)
            )
        
        assert result == "success"
        assert mock_func2.call_count == 2


class TestIsRetriableHttpError:
    """Test HTTP error code classification."""
    
    def test_server_errors_retriable(self):
        """Test 5xx server errors are retriable."""
        assert is_retriable_http_error(500) is True
        assert is_retriable_http_error(502) is True
        assert is_retriable_http_error(503) is True
        assert is_retriable_http_error(504) is True
        assert is_retriable_http_error(599) is True
    
    def test_rate_limit_retriable(self):
        """Test rate limit error is retriable."""
        assert is_retriable_http_error(429) is True
    
    def test_timeout_retriable(self):
        """Test timeout error is retriable."""
        assert is_retriable_http_error(408) is True
    
    def test_client_errors_not_retriable(self):
        """Test 4xx client errors are not retriable (except special cases)."""
        assert is_retriable_http_error(400) is False
        assert is_retriable_http_error(401) is False
        assert is_retriable_http_error(403) is False
        assert is_retriable_http_error(404) is False
    
    def test_success_codes_not_retriable(self):
        """Test 2xx success codes are not retriable."""
        assert is_retriable_http_error(200) is False
        assert is_retriable_http_error(201) is False
        assert is_retriable_http_error(204) is False