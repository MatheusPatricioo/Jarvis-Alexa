from __future__ import annotations

"""Entry point of the Alexa-hosted skill (handler: lambda_function.lambda_handler).

Composition root: the only place that knows every concrete class.
"""

import logging
import os

from ask_sdk_core.skill_builder import SkillBuilder
from dotenv import load_dotenv

from jarvis_skill.application.voice_commands import VoiceCommands
from jarvis_skill.infrastructure.config import load_config
from jarvis_skill.infrastructure.mqtt_command_publisher import MqttCommandPublisher
from jarvis_skill.infrastructure.uuid_request_ids import UuidRequestIdGenerator
from jarvis_skill.presentation.alexa_handlers import (
    LoggingExceptionHandler,
    build_request_handlers,
)

logging.getLogger().setLevel(logging.INFO)

# Alexa-hosted skills have no environment settings, so the secrets live in lambda/.env.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
config = load_config(os.environ)
voice_commands = VoiceCommands(MqttCommandPublisher(config), UuidRequestIdGenerator())

skill_builder = SkillBuilder()
for request_handler in build_request_handlers(voice_commands, config.voice_name):
    skill_builder.add_request_handler(request_handler)
skill_builder.add_exception_handler(LoggingExceptionHandler(config.voice_name))

lambda_handler = skill_builder.lambda_handler()
