from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # URL del front (enlaces en correos: verificación y restablecer contraseña)
    frontend_base_url: str = "http://localhost:5173"

    smtp_email: str = ""
    smtp_password: str = ""
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587

    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = "root"
    mysql_database: str = "bd_5coin"

    # Si true, al arrancar borra tablas de la app y las recrea (solo desarrollo / migración).
    recreate_db_schema: bool = False

    jwt_secret: str = "change-me-in-production-use-openssl-rand-hex-32"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    admin_bootstrap_emails: str = ""
    api_public_url: str = "http://127.0.0.1:8000"

    @property
    def database_url(self) -> str:
        user = self.mysql_user
        password = self.mysql_password.replace("@", "%40")
        return (
            f"mysql+pymysql://{user}:{password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_email.strip() and self.smtp_password.strip())

    @property
    def frontend_origin(self) -> str:
        return self.frontend_base_url.rstrip("/")

    @property
    def admin_bootstrap_email_list(self) -> list[str]:
        return [x.strip().lower() for x in self.admin_bootstrap_emails.split(",") if x.strip()]


settings = Settings()
