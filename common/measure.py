"""Medidas de un sólido para compararlo con la especificación de la pieza. Todo en mm.

Lo usan los tests de cada pieza (`tests/test_<pieza>.py`) para afirmar sus medidas críticas, y
el agente, al comparar el modelo con la tabla del README antes de pedir una impresión. Las
medidas salen de la geometría exacta (intersecciones con una recta, caras cilíndricas), no de
una malla ni de la caja envolvente, salvo `size`.

Convención: `direction` es un vector, no hace falta que sea unitario; `point` es un punto 3D.
"""

from dataclasses import dataclass

from build123d import Axis, Face, GeomType, Shape, Vector, VectorLike
from OCP.BRepAdaptor import BRepAdaptor_Surface

# Dos valores a menos de esto se consideran la misma coordenada (ruido del núcleo B-rep).
TOLERANCE = 1e-6
# Un agujero se busca a esta distancia como mucho del punto que se pide.
HOLE_SEARCH_RADIUS = 0.5  # mm


@dataclass(frozen=True)
class Hole:
    """Un agujero cilíndrico: cara (o caras) cilíndrica con el material por fuera."""

    diameter: float  # mm
    center: Vector  # punto del eje a media longitud
    direction: Vector  # dirección unitaria del eje
    length: float  # mm, a lo largo del eje

    @property
    def radius(self) -> float:
        return self.diameter / 2


def size(shape: Shape) -> tuple[float, float, float]:
    """Tamaño de la caja envolvente (X, Y, Z)."""
    extent = shape.bounding_box().size
    return (extent.X, extent.Y, extent.Z)


def spans(shape: Shape, point: VectorLike, direction: VectorLike) -> list[tuple[float, float]]:
    """Tramos de material que atraviesa la recta por `point` en `direction`.

    Cada tramo es (inicio, fin) en mm desde `point`, en el sentido de `direction` (negativo si
    queda detrás). Vacío si la recta no toca el sólido.
    """
    axis = Axis(point, direction)
    hits = shape.find_intersection_points(axis)
    params = sorted({round((hit - axis.position).dot(axis.direction), 6) for hit, _ in hits})
    result = []
    for start, end in zip(params, params[1:], strict=False):
        middle = axis.position + axis.direction * ((start + end) / 2)
        if _inside(shape, middle):
            result.append((start, end))
    return result


def thickness(shape: Shape, point: VectorLike, direction: VectorLike) -> float:
    """Grosor del material en `point` medido a lo largo de `direction` (pared, placa, techo).

    `point` tiene que estar dentro del material: si no, es que la pieza no tiene ahí lo que la
    especificación dice, y se avisa con un error en vez de devolver 0.
    """
    for start, end in spans(shape, point, direction):
        if start - TOLERANCE <= 0 <= end + TOLERANCE:
            return end - start
    raise ValueError(f"no hay material en {Vector(point)}: {spans(shape, point, direction)}")


def gap(shape: Shape, point: VectorLike, direction: VectorLike) -> float:
    """Hueco en `point` entre dos tramos de material a lo largo de `direction` (holgura, ranura).

    `point` tiene que estar en el vacío y con material a los dos lados; si no, error.
    """
    material = spans(shape, point, direction)
    for (_, end_before), (start_after, _) in zip(material, material[1:], strict=False):
        if end_before - TOLERANCE <= 0 <= start_after + TOLERANCE:
            return start_after - end_before
    raise ValueError(f"{Vector(point)} no está en un hueco entre material: {material}")


def holes(shape: Shape, direction: VectorLike | None = None) -> list[Hole]:
    """Agujeros cilíndricos del sólido; con `direction`, solo los de eje paralelo a ella.

    Un cilindro partido en varias caras (lo habitual tras una operación booleana) cuenta una
    sola vez. Los cilindros convexos (un pivote, un tubo por fuera) no son agujeros.
    """
    wanted = Vector(direction).normalized() if direction is not None else None
    found: dict[tuple, Hole] = {}
    for face in shape.faces().filter_by(GeomType.CYLINDER):
        radius, axis = _cylinder(face)
        if wanted is not None and abs(axis.direction.dot(wanted)) < 1 - TOLERANCE:
            continue
        surface_point = face.position_at(0.5, 0.5)
        radial = surface_point - _closest_on_axis(axis, surface_point)
        if face.normal_at(surface_point).dot(radial) > 0:
            continue  # el material está por dentro del cilindro: no es un agujero
        params = [(Vector(v) - axis.position).dot(axis.direction) for v in face.vertices()]
        if not params:
            continue
        start, end = min(params), max(params)
        line_point = _closest_on_axis(axis, Vector(0, 0, 0))
        key = (
            round(radius, 4),
            *(round(c, 4) for c in line_point),
            *(round(abs(c), 4) for c in axis.direction),
        )
        previous = found.get(key)
        if previous is not None:
            # Otra cara del mismo cilindro: el agujero abarca las dos.
            previous_mid = (previous.center - axis.position).dot(axis.direction)
            start = min(start, previous_mid - previous.length / 2)
            end = max(end, previous_mid + previous.length / 2)
        found[key] = Hole(
            diameter=2 * radius,
            center=axis.position + axis.direction * ((start + end) / 2),
            direction=axis.direction,
            length=end - start,
        )
    return list(found.values())


def hole_at(shape: Shape, point: VectorLike, direction: VectorLike) -> Hole:
    """El agujero de eje paralelo a `direction` que pasa por `point` (a menos de 0,5 mm)."""
    candidates = holes(shape, direction)
    target = Vector(point)

    def distance(hole: Hole) -> float:
        return (target - _closest_on_axis(Axis(hole.center, hole.direction), target)).length

    nearest = min(candidates, key=distance, default=None)
    if nearest is None or distance(nearest) > HOLE_SEARCH_RADIUS:
        raise ValueError(f"no hay agujero con eje por {target} en dirección {Vector(direction)}")
    return nearest


def _cylinder(face: Face) -> tuple[float, Axis]:
    """Radio y eje de una cara cilíndrica, también si está recortada (`Face.radius` da None)."""
    cylinder = BRepAdaptor_Surface(face.wrapped).Cylinder()
    location, direction = cylinder.Axis().Location(), cylinder.Axis().Direction()
    return cylinder.Radius(), Axis(Vector(location), Vector(direction))


def _inside(shape: Shape, point: Vector) -> bool:
    """`Shape.is_inside` solo responde por un sólido; un Compound se mira sólido a sólido."""
    return any(solid.is_inside(point) for solid in shape.solids())


def _closest_on_axis(axis: Axis, point: Vector) -> Vector:
    offset = (point - axis.position).dot(axis.direction)
    return axis.position + axis.direction * offset
