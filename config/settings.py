"""Production configuration using Pydantic Settings."""
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings from environment variables."""
    
    # Database Configuration
    starrocks_host: str = Field("172.16.10.13", env="STARROCKS_HOST")
    starrocks_port: int = Field(9030, env="STARROCKS_PORT")
    starrocks_user: str = Field("root", env="STARROCKS_USERNAME")
    starrocks_password: str = Field("", env="STARROCKS_PASSWORD")
    
    # Database Names
    source_db: str = Field("c1s1_billing_crm_dev_starrocks", env="SOURCE_DATABASE")
    warehouse_db: str = Field("sreekartest_11_26", env="WAREHOUSE_DATABASE")
    
    @property
    def metadata_db(self) -> str:
        """Auto-generate metadata database name."""
        return f"{self.warehouse_db}_metadata"
    
    # Performance
    max_workers: int = Field(10, env="MAX_WORKERS")
    batch_size: int = Field(1000, env="BATCH_SIZE")
    connection_pool_size: int = Field(5, env="CONNECTION_POOL_SIZE")
    query_timeout_seconds: int = Field(300, env="QUERY_TIMEOUT_SECONDS")
    
    # Retry Logic
    max_retries: int = Field(3, env="MAX_RETRIES")
    retry_backoff: float = Field(2.0, env="RETRY_BACKOFF")
    retry_max_wait: int = Field(60, env="RETRY_MAX_WAIT")
    
    # Sync Schedule
    sync_interval_minutes: int = Field(5, env="SYNC_INTERVAL_MINUTES")
    
    # Logging
    log_level: str = Field("INFO", env="LOG_LEVEL")
    log_file: str = Field(
        "/home/voltus-wave/starrocks/logs/warehouse_sync.log",
        env="LOG_FILE"
    )
    
    # FastAPI
    api_host: str = Field("0.0.0.0", env="API_HOST")
    api_port: int = Field(8000, env="API_PORT")
    api_workers: int = Field(4, env="API_WORKERS")
    api_reload: bool = Field(False, env="API_RELOAD")
    
    # Feature Flags
    skip_failed_tables: bool = Field(True, env="SKIP_FAILED_TABLES")
    create_mvs: bool = Field(True, env="CREATE_MVS")
    drop_existing_objects: bool = Field(True, env="DROP_EXISTING_OBJECTS")
    validate_data_before_insert: bool = Field(
        True,
        env="VALIDATE_DATA_BEFORE_INSERT"
    )
    
    class Config:
        """Pydantic config."""
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"


# Global settings instance
settings = Settings()
