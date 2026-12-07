# Guía de la Dirección de Posgrado — entorno de demostración

El entorno contiene **datos ficticios**. Esta guía describe el portal y la gestión de catálogos que usa la Dirección. El equipo del frontend debe revisar los nombres finales de pantalla antes de la capacitación.

## Ingresar

Abra `/portal/` e ingrese con la cuenta de **Director** facilitada por el equipo. La sesión del portal dura ocho horas. El portal muestra el trabajo de interesados y los informes. Para administrar catálogos, abra `/gestion/` con una cuenta autorizada; el administrador no reemplaza las pantallas del portal.

## IA y Analítica

En **IA y Analítica** revise los **indicadores** del ciclo actual: volumen de interesados, avance entre etapas, tiempo de primera respuesta y motivos de no conversión. Compare con el **historial por ciclo** para ver cómo cambiaron los resultados entre procesos de admisión. Los ciclos anteriores de la demostración son sintéticos; sus cifras sirven para practicar la lectura, no para informar resultados institucionales.

La sección de **predicciones** estima la probabilidad de avance de cada interesado según los datos registrados y la versión del modelo entrenado. Es una ayuda para priorizar revisión humana: una probabilidad alta o baja no decide la admisión ni sustituye el contacto. Revise la fecha, la versión del modelo y la calidad de los datos antes de interpretar el número. Si no hay un modelo publicado, pida al equipo que ejecute el entrenamiento previsto en el runbook.

El **resumen diario** por correo señala casos que requieren atención al Personal UPG. La Dirección no es destinataria de ese correo. En la demostración se envía mediante una ejecución manual del programador, como máximo una vez por destinatario al día. Pida al personal que contraste sus alertas con el tablero y los indicadores del portal.

## Administrar programas y ciclos

En `/gestion/`, use **Programas** para revisar el nombre, código, estado activo y enlace del folleto. Un programa inactivo no aparece como opción de registro. Compruebe los enlaces antes de publicarlos. Use **Procesos de admisión** para revisar el ciclo actual y los ciclos históricos; solo debe haber un ciclo vigente para los registros nuevos. Coordine cualquier cambio con el equipo responsable para no alterar la demostración ni el significado de los informes. El personal UPG no administra estos catálogos.

## Práctica para la capacitación

Sin ayuda: ingrese, abra **IA y Analítica**, explique un indicador y una predicción con sus límites, compare dos ciclos y ubique un programa y un proceso de admisión en `/gestion/`. Informe al facilitador cualquier etiqueta que difiera de esta guía.
