"""
Parallel Execution Framework

Executes table operations in parallel for maximum performance.
Includes retry logic, error handling, and progress tracking.
"""
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from typing import List, Dict, Callable, Any
from dataclasses import dataclass
import logging
from tenacity import retry, stop_after_attempt, wait_exponential

from config import settings
from core.exceptions import ParallelExecutionError, RetryExhaustedError

logger = logging.getLogger(__name__)


@dataclass
class TaskResult:
    """Result of a task execution."""
    
    task_id: str
    success: bool
    result: Any = None
    error: str = None
    retry_count: int = 0


class ParallelExecutor:
    """
    Execute tasks in parallel with automatic retry and error handling.
    
    Supports both ProcessPoolExecutor (CPU-bound) and ThreadPoolExecutor (I/O-bound).
    """
    
    def __init__(
        self,
        max_workers: int = None,
        use_processes: bool = False
    ):
        """
        Initialize parallel executor.
        
        Args:
            max_workers: Number of parallel workers (default: from settings)
            use_processes: Use processes instead of threads
        """
        self.max_workers = max_workers or settings.max_workers
        self.use_processes = use_processes
        self.executor_class = (
            ProcessPoolExecutor if use_processes else ThreadPoolExecutor
        )
    
    def execute_parallel(
        self,
        tasks: List[Dict[str, Any]],
        worker_func: Callable,
        task_name: str = "task"
    ) -> List[TaskResult]:
        """
        Execute tasks in parallel.
        
        Args:
            tasks: List of task configurations (dicts)
            worker_func: Function to execute for each task
            task_name: Name for logging
            
        Returns:
            List of TaskResult objects
        """
        logger.info(
            f"Starting parallel execution: {len(tasks)} {task_name}(s) "
            f"with {self.max_workers} workers"
        )
        
        results = []
        
        with self.executor_class(max_workers=self.max_workers) as executor:
            # Submit all tasks
            future_to_task = {}
            for i, task in enumerate(tasks):
                task_id = task.get('id', f"{task_name}_{i}")
                future = executor.submit(
                    self._execute_with_retry,
                    worker_func,
                    task,
                    task_id
                )
                future_to_task[future] = (task_id, task)
            
            # Collect results as they complete
            completed = 0
            for future in as_completed(future_to_task):
                task_id, task = future_to_task[future]
                completed += 1
                
                try:
                    result = future.result()
                    results.append(result)
                    
                    if result.success:
                        logger.info(
                            f"✓ [{completed}/{len(tasks)}] {task_id} succeeded"
                        )
                    else:
                        logger.error(
                            f"✗ [{completed}/{len(tasks)}] {task_id} failed: "
                            f"{result.error}"
                        )
                
                except Exception as e:
                    logger.error(
                        f"✗ [{completed}/{len(tasks)}] {task_id} "
                        f"unexpected error: {e}"
                    )
                    results.append(TaskResult(
                        task_id=task_id,
                        success=False,
                        error=str(e)
                    ))
        
        # Summary
        success_count = sum(1 for r in results if r.success)
        failure_count = len(results) - success_count
        
        logger.info(
            f"Parallel execution complete: "
            f"{success_count} succeeded, {failure_count} failed"
        )
        
        return results
    
    def _execute_with_retry(
        self,
        worker_func: Callable,
        task: Dict[str, Any],
        task_id: str
    ) -> TaskResult:
        """
        Execute task with retry logic.
        
        Args:
            worker_func: Function to execute
            task: Task configuration
            task_id: Task identifier
            
        Returns:
            TaskResult
        """
        retry_count = 0
        last_error = None
        
        for attempt in range(settings.max_retries + 1):
            try:
                result = worker_func(task)
                return TaskResult(
                    task_id=task_id,
                    success=True,
                    result=result,
                    retry_count=retry_count
                )
            
            except Exception as e:
                last_error = str(e)
                retry_count += 1
                
                if attempt < settings.max_retries:
                    wait_time = min(
                        settings.retry_backoff ** attempt,
                        settings.retry_max_wait
                    )
                    logger.warning(
                        f"Task {task_id} failed (attempt {attempt + 1}), "
                        f"retrying in {wait_time}s: {e}"
                    )
                    import time
                    time.sleep(wait_time)
                else:
                    logger.error(
                        f"Task {task_id} failed after {settings.max_retries} "
                        f"retries: {e}"
                    )
        
        return TaskResult(
            task_id=task_id,
            success=False,
            error=last_error,
            retry_count=retry_count
        )


class BatchProcessor:
    """Process items in batches for better performance."""
    
    def __init__(self, batch_size: int = None):
        """
        Initialize batch processor.
        
        Args:
            batch_size: Items per batch (default: from settings)
        """
        self.batch_size = batch_size or settings.batch_size
    
    def create_batches(
        self,
        items: List[Any],
        batch_size: int = None
    ) -> List[List[Any]]:
        """
        Split items into batches.
        
        Args:
            items: List of items
            batch_size: Override default batch size
            
        Returns:
            List of batches
        """
        size = batch_size or self.batch_size
        return [
            items[i:i + size]
            for i in range(0, len(items), size)
        ]
