import getpass
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from core.models import Profile, Client, Operator, Gate
from core.rules import DEFAULT_PROFILES
from core.auth import PERMISSIONS

class Command(BaseCommand):
    help = "Initialize profiles and an operator. Existing users/passwords are never overwritten."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="admin")
        parser.add_argument("--profiles-only", action="store_true")

    def handle(self, *args, **options):
        with transaction.atomic():
            for slug, (name, description, attrs) in DEFAULT_PROFILES.items():
                Profile.objects.get_or_create(slug=slug, defaults={"name": name, "description": description,
                    "rules": {"attributes": attrs, "threshold": .8, "exclusions": []}})
            Gate.objects.get_or_create(pk=1)
        if options["profiles_only"]:
            self.stdout.write("Profiles ready; existing rules preserved.")
            return
        User = get_user_model()
        username = options["username"]
        if User.objects.filter(username=username).exists():
            self.stdout.write("User exists; no password or permissions changed.")
            return
        password = getpass.getpass("New administrator password: ")
        if password != getpass.getpass("Repeat password: "):
            raise CommandError("Passwords differ")
        try:
            validate_password(password, User(username=username))
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc
        with transaction.atomic():
            user = User.objects.create_user(username, password=password, is_staff=True)
            client = Client.objects.create(name="Panel interno", permissions=sorted(PERMISSIONS))
            client.profiles.set(Profile.objects.all())
            Operator.objects.create(user=user, client=client)
        self.stdout.write("Administrator created. No credential printed or saved in source.")
