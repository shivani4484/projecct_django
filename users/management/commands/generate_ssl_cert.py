"""
Management command to generate self-signed SSL certificates for development.
"""

from django.core.management.base import BaseCommand
from django.conf import settings
import os
import subprocess
from pathlib import Path


class Command(BaseCommand):
    help = 'Generate self-signed SSL certificates for development'

    def add_arguments(self, parser):
        parser.add_argument(
            '--domain',
            type=str,
            default='localhost',
            help='Domain name for the certificate (default: localhost)'
        )
        parser.add_argument(
            '--output-dir',
            type=str,
            default='ssl',
            help='Output directory for certificates (default: ssl)'
        )
        parser.add_argument(
            '--days',
            type=int,
            default=365,
            help='Certificate validity in days (default: 365)'
        )

    def handle(self, *args, **options):
        domain = options['domain']
        output_dir = Path(settings.BASE_DIR) / options['output_dir']
        days = options['days']

        # Create output directory if it doesn't exist
        output_dir.mkdir(exist_ok=True)

        cert_file = output_dir / f'{domain}.crt'
        key_file = output_dir / f'{domain}.key'

        self.stdout.write(f'Generating SSL certificate for {domain}...')

        try:
            # Generate private key
            subprocess.run([
                'openssl', 'genrsa', '-out', str(key_file), '2048'
            ], check=True, capture_output=True)

            # Generate certificate signing request
            csr_file = output_dir / f'{domain}.csr'
            subprocess.run([
                'openssl', 'req', '-new', '-key', str(key_file),
                '-out', str(csr_file),
                '-subj', f'/C=US/ST=State/L=City/O=Organization/CN={domain}'
            ], check=True, capture_output=True)

            # Generate self-signed certificate
            subprocess.run([
                'openssl', 'x509', '-req', '-days', str(days),
                '-in', str(csr_file), '-signkey', str(key_file),
                '-out', str(cert_file)
            ], check=True, capture_output=True)

            # Clean up CSR file
            csr_file.unlink()

            self.stdout.write(
                self.style.SUCCESS(
                    f'SSL certificate generated successfully!\n'
                    f'Certificate: {cert_file}\n'
                    f'Private Key: {key_file}\n\n'
                    f'To use with Django development server:\n'
                    f'python manage.py runsslserver --certificate {cert_file} --key {key_file}'
                )
            )

        except subprocess.CalledProcessError as e:
            self.stdout.write(
                self.style.ERROR(
                    f'Error generating SSL certificate: {e}\n'
                    f'Make sure OpenSSL is installed and available in PATH.'
                )
            )
        except FileNotFoundError:
            self.stdout.write(
                self.style.ERROR(
                    'OpenSSL not found. Please install OpenSSL to generate certificates.\n'
                    'On Ubuntu/Debian: sudo apt-get install openssl\n'
                    'On macOS: brew install openssl\n'
                    'On Windows: Download from https://slproweb.com/products/Win32OpenSSL.html'
                )
            )