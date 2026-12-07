"""Report response serializers (feature 002). Spanish field names per ADR-0013.

Schema-only: the view returns the dictionaries built by `apps.reporting.selectors`.
"""

from rest_framework import serializers


class CycleSummarySerializer(serializers.Serializer):
    proceso = serializers.CharField()
    vigente = serializers.BooleanField()
    interesados = serializers.IntegerField()
    postulantes = serializers.IntegerField()
    admitidos = serializers.IntegerField()
    conversion = serializers.FloatField(help_text="Porcentaje, 1 decimal")
    mediana_horas_primera_respuesta = serializers.FloatField(allow_null=True)
    sintetico = serializers.BooleanField(
        help_text="Adicional (G16): true si todos los interesados del proceso son sintéticos."
    )


class ProjectionSerializer(serializers.Serializer):
    proceso = serializers.CharField()
    avance_calendario = serializers.FloatField(help_text="Porcentaje, 1 decimal")
    interesados_hoy = serializers.IntegerField()
    fraccion_historica_a_esta_fecha = serializers.FloatField(min_value=0, max_value=1)
    interesados_esperados_al_cierre = serializers.IntegerField(allow_null=True)
    cierre_inscripciones = serializers.DateField()


class OverviewSerializer(serializers.Serializer):
    historico = CycleSummarySerializer(many=True)
    proyeccion = ProjectionSerializer(allow_null=True)
