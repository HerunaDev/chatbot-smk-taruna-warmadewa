"""Handler WhatsApp via Fonnte."""

import logging
import os
import re

import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


def normalize_number(number: str) -> str:
    """'+62 812-...', '0812...', 'whatsapp:+62812...' -> '62812...'"""
    digits = re.sub(r"\D", "", number or "")
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    return digits


class FonnteHandler:

    def __init__(self, timeout: float = None):
        self.token = os.getenv('FONNTE_TOKEN')
        self.api_url = 'https://api.fonnte.com/send'
        self.timeout = timeout or float(os.getenv('FONNTE_TIMEOUT', 15))
        if not self.token:
            raise ValueError("FONNTE_TOKEN tidak ditemukan di .env")

    def send_message(self, to_number, message):
        try:
            resp = requests.post(
                self.api_url,
                headers={'Authorization': self.token},
                data={'target': normalize_number(to_number), 'message': message, 'countryCode': '62'},
                timeout=self.timeout,
            )
            result = resp.json()
            if resp.status_code == 200 and result.get('status'):
                return {'success': True, 'message_id': result.get('id'), 'status': 'sent', 'error': None}
            return {'success': False, 'message_id': None, 'status': 'failed',
                    'error': result.get('reason', 'Unknown error')}
        except Exception as e:
            logger.error("Error sending message: %s", e)
            return {'success': False, 'message_id': None, 'status': 'failed', 'error': str(e)}

    @staticmethod
    def parse_incoming_message(data):
        """Fonnte: {"device","sender","message","member","name","id",...}"""
        sender = str(data.get('sender') or '')
        is_group = bool(data.get('member')) or sender.endswith('@g.us') \
            or str(data.get('isgroup', '')).lower() in ('1', 'true')
        return {
            'from': sender,
            'body': data.get('message') or '',
            'device': str(data.get('device') or ''),
            'name': data.get('name') or 'Unknown',
            'id': data.get('id') or None,
            'is_group': is_group,
        }
