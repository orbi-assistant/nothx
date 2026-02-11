"""Retry utilities for network operations."""

import logging
import time
from typing import Callable, TypeVar, Any
import random

logger = logging.getLogger("nothx.retry")

T = TypeVar("T")


def exponential_backoff_retry(
    func: Callable[..., T],
    max_retries: int = 3,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    retriable_exceptions: tuple[type[Exception], ...] = (Exception,),
    *args: Any,
    **kwargs: Any,
) -> T:
    """
    Execute a function with exponential backoff retry logic.
    
    Args:
        func: Function to execute
        max_retries: Maximum number of retry attempts
        initial_delay: Initial delay in seconds
        max_delay: Maximum delay in seconds
        exponential_base: Base for exponential backoff
        jitter: Add random jitter to delays to prevent thundering herd
        retriable_exceptions: Tuple of exceptions that should trigger retry
        *args: Positional arguments for func
        **kwargs: Keyword arguments for func
        
    Returns:
        Result of the function call
        
    Raises:
        The last exception if all retries fail
    """
    last_exception = None
    
    for attempt in range(max_retries + 1):
        try:
            return func(*args, **kwargs)
        except retriable_exceptions as e:
            last_exception = e
            
            if attempt == max_retries:
                func_name = getattr(func, '__name__', repr(func))
                logger.warning(
                    "All %d retry attempts failed for %s: %s",
                    max_retries,
                    func_name,
                    str(e)
                )
                raise
            
            # Calculate delay with exponential backoff
            delay = min(initial_delay * (exponential_base ** attempt), max_delay)
            
            # Add jitter if enabled
            if jitter:
                delay = delay * (0.5 + random.random())
            
            func_name = getattr(func, '__name__', repr(func))
            logger.debug(
                "Retry attempt %d/%d for %s after %.2fs delay. Error: %s",
                attempt + 1,
                max_retries,
                func_name,
                delay,
                str(e)
            )
            
            time.sleep(delay)
    
    # This should never be reached, but just in case
    if last_exception:
        raise last_exception
    raise RuntimeError("Unexpected retry logic error")


def is_retriable_http_error(status_code: int) -> bool:
    """
    Determine if an HTTP status code indicates a retriable error.
    
    Args:
        status_code: HTTP status code
        
    Returns:
        True if the error is retriable, False otherwise
    """
    # Server errors (5xx) are generally retriable
    if 500 <= status_code < 600:
        return True
    
    # Rate limiting (429) is retriable
    if status_code == 429:
        return True
    
    # Request timeout (408) is retriable
    if status_code == 408:
        return True
    
    # Some gateway errors are retriable
    if status_code in (502, 503, 504):
        return True
    
    return False