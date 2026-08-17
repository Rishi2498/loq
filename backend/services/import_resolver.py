from __future__ import annotations

import ast


class ImportResolver:
    """
    Automatically resolves missing imports for generated code.

    Supports:
    ----------
    - Python
    - Django
    - DRF
    - FastAPI
    - Flask

    Later:
    - React
    - Vue
    - Angular
    """

    def __init__(self):

        self.python_imports = {

            # Django
            "authenticate":
                "from django.contrib.auth import authenticate",

            "login":
                "from django.contrib.auth import login",

            "logout":
                "from django.contrib.auth import logout",

            "User":
                "from django.contrib.auth.models import User",

            "path":
                "from django.urls import path",

            "include":
                "from django.urls import include",

            "render":
                "from django.shortcuts import render",

            "redirect":
                "from django.shortcuts import redirect",

            "JsonResponse":
                "from django.http import JsonResponse",

            # Django REST Framework

            "APIView":
                "from rest_framework.views import APIView",

            "Response":
                "from rest_framework.response import Response",

            "status":
                "from rest_framework import status",

            "serializers":
                "from rest_framework import serializers",

            "ModelSerializer":
                "from rest_framework import serializers",

            "Token":
                "from rest_framework.authtoken.models import Token",

            # FastAPI

            "FastAPI":
                "from fastapi import FastAPI",

            "HTTPException":
                "from fastapi import HTTPException",

            # Flask

            "Flask":
                "from flask import Flask",

            "request":
                "from flask import request",

            "jsonify":
                "from flask import jsonify",

        }

    # -------------------------------------------------------

    def resolve(

        self,

        code: str,

        project_context=None,

    ) -> str:

        try:

            tree = ast.parse(code)

        except Exception:

            return code

        used = self._collect_names(tree)

        imported = self._collect_imports(tree)

        missing = []

        for name in sorted(used):

            if name in imported:

                continue

            if name not in self.python_imports:

                continue

            missing.append(

                self.python_imports[name]

            )

        if not missing:

            return code

        return "\n".join(missing) + "\n\n" + code

    # -------------------------------------------------------

    def _collect_names(

        self,

        tree,

    ):

        names = set()

        for node in ast.walk(tree):

            if isinstance(node, ast.Name):

                names.add(node.id)

        return names

    # -------------------------------------------------------

    def _collect_imports(

        self,

        tree,

    ):

        imports = set()

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    imports.add(alias.asname or alias.name)

            elif isinstance(node, ast.ImportFrom):

                for alias in node.names:

                    imports.add(alias.asname or alias.name)

        return imports