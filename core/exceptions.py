"""Custom exceptions for warehouse operations."""


class WarehouseException(Exception):
    """Base exception for all warehouse operations."""
    
    def __init__(self, message: str, table_name: str = None, details: dict = None):
        self.message = message
        self.table_name = table_name
        self.details = details or {}
        super().__init__(self.message)
    
    def __str__(self):
        if self.table_name:
            return f"{self.message} [Table: {self.table_name}]"
        return self.message


class ConfigurationError(WarehouseException):
    """Configuration error."""
    pass


class ConnectionError(WarehouseException):
    """Database connection error."""
    pass


class SchemaDetectionError(WarehouseException):
    """Schema detection failed."""
    pass


class TableBuildError(WarehouseException):
    """Table build failed."""
    pass


class DataValidationError(WarehouseException):
    """Data validation failed."""
    pass


class DataSyncError(WarehouseException):
    """Data synchronization failed."""
    pass


class MetadataError(WarehouseException):
    """Metadata operation failed."""
    pass


class ParallelExecutionError(WarehouseException):
    """Parallel execution failed."""
    pass


class RetryExhaustedError(WarehouseException):
    """Max retries exhausted."""
    pass
