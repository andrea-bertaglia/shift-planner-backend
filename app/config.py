"""Configurazione dell'applicazione: legge le variabili dal file .env in un unico punto."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Impostazioni(BaseSettings):
    """Valori letti dal .env (o dalle variabili d'ambiente).

    I default sono quelli di .env.example: servono solo per far partire l'app in locale.
    In produzione vanno sempre sovrascritti nel .env (soprattutto JWT_SECRET).
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/shift_planner"
    database_url_test: str = "postgresql+psycopg://postgres:postgres@localhost:5432/shift_planner_test"
    # Segreto FINTO, da sostituire nel .env: pyjwt richiede almeno 32 byte per firmare con HS256.
    jwt_secret: str = "cambiami-con-una-chiave-segreta-di-almeno-32-caratteri"
    jwt_scadenza_ore: int = 8
    frontend_url: str = "http://localhost:3000"


# Unica istanza da importare nel resto del codice: from app.config import impostazioni
impostazioni = Impostazioni()
