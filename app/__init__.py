"""Lógica de ¿Que tempo vai facer?, separada por responsabilidad:

- config        constantes (URLs, objetivo, hiperparámetros, caducidad)
- meteogalicia  hablar con la API de datos abiertos (estaciones e histórico)
- features      ingeniería de features sobre el histórico
- entrenamiento entrenar, evaluar contra el baseline y construir la respuesta
"""
