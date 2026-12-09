"""Medidas de un sólido para compararlo con la especificación de la pieza. Todo en mm.

Lo usan los tests de cada pieza (`tests/test_<pieza>.py`) para afirmar sus medidas críticas, y
el agente, al comparar el modelo con la tabla del README antes de pedir una impresión. Las
medidas salen de la geometría exacta (intersecciones con una recta, caras cilíndricas), no de
una malla ni de la caja envolvente, salvo `size`.

Convención: `direction` es un vector, no hace falta que sea unitario; `point` es un punto 3D.
"""

from collections import OrderedDict
from dataclasses import dataclass

from build123d import Axis, Face, GeomType, Shape, Solid, Vector, VectorLike
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_IN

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

    def diameter_segment(self, across: VectorLike) -> "Segment":
        """El diámetro a media longitud, en la dirección `across` (perpendicular al eje)."""
        side = Vector(across).normalized()
        if abs(side.dot(self.direction)) > TOLERANCE:
            raise ValueError(f"{Vector(across)} no es perpendicular al eje {self.direction}")
        return Segment(self.center - side * self.radius, self.center + side * self.radius)


@dataclass(frozen=True)
class Segment:
    """Una distancia medida con los dos puntos entre los que se midió (3D, CAD, mm).

    Es lo que el catálogo dibuja como cota sobre el modelo: los puntos salen de la misma
    medida que da el valor, no se estiman aparte. `length` es la distancia entre ellos.
    """

    start: Vector
    end: Vector

    @property
    def length(self) -> float:
        return (self.end - self.start).length

    def trimmed(self, start: float = 0.0, end: float = 0.0) -> "Segment":
        """El mismo tramo con cada extremo movido hacia dentro (negativo: hacia fuera).

        Para una medida definida como "el tramo menos X" (altura sobre una base, anchura
        exterior = interior + 2 paredes): el extremo que se mueve es el que la definición mueve.
        """
        direction = (self.end - self.start).normalized()
        return Segment(self.start + direction * start, self.end - direction * end)


def size(shape: Shape) -> tuple[float, float, float]:
    """Tamaño de la caja envolvente (X, Y, Z)."""
    extent = shape.bounding_box().size
    return (extent.X, extent.Y, extent.Z)


def extent(shape: Shape, axis: str, at: VectorLike | None = None) -> Segment:
    """Lo que ocupa la caja envolvente a lo largo de `axis` ("X", "Y" o "Z") como tramo.

    `at` da las otras dos coordenadas del tramo (el centro de la caja si no se da); su
    longitud es la de `size` en ese eje.
    """
    box = shape.bounding_box()
    index = "XYZ".index(axis.upper())
    centre = Vector(at) if at is not None else box.center()
    low, high = [centre.X, centre.Y, centre.Z], [centre.X, centre.Y, centre.Z]
    low[index], high[index] = (box.min.X, box.min.Y, box.min.Z)[index], (
        box.max.X,
        box.max.Y,
        box.max.Z,
    )[index]
    return Segment(Vector(*low), Vector(*high))


def spans(shape: Shape, point: VectorLike, direction: VectorLike) -> list[tuple[float, float]]:
    """Tramos de material que atraviesa la recta por `point` en `direction`.

    Cada tramo es (inicio, fin) en mm desde `point`, en el sentido de `direction` (negativo si
    queda detrás). Vacío si la recta no toca el sólido.
    """
    line = _Line(shape, point, direction)
    return [interval for interval in line.intervals if line.is_material(interval)]


def thickness_segment(shape: Shape, point: VectorLike, direction: VectorLike) -> Segment:
    """El tramo de material que contiene a `point` a lo largo de `direction`, de cara a cara.

    `point` tiene que estar dentro del material: si no, es que la pieza no tiene ahí lo que la
    especificación dice, y se avisa con un error en vez de devolver 0.
    """
    line = _Line(shape, point, direction)
    for interval in line.intervals:
        if interval[0] - TOLERANCE <= 0 <= interval[1] + TOLERANCE and line.is_material(interval):
            return line.segment(*interval)
    raise ValueError(f"no hay material en {Vector(point)}: {spans(shape, point, direction)}")


def thickness(shape: Shape, point: VectorLike, direction: VectorLike) -> float:
    """Grosor del material en `point` medido a lo largo de `direction` (pared, placa, techo)."""
    return thickness_segment(shape, point, direction).length


def gap_segment(shape: Shape, point: VectorLike, direction: VectorLike) -> Segment:
    """El hueco que contiene a `point` entre dos tramos de material a lo largo de `direction`.

    `point` tiene que estar en el vacío y con material a los dos lados; si no, error.
    """
    line = _Line(shape, point, direction)
    intervals = line.intervals
    # El primer tramo de material que empieza en `point` o después, y el anterior a él.
    first_ahead = next(
        (i for i, (start, _) in enumerate(intervals) if start >= -TOLERANCE), len(intervals)
    )
    after = next((iv for iv in intervals[first_ahead:] if line.is_material(iv)), None)
    before = next((iv for iv in reversed(intervals[:first_ahead]) if line.is_material(iv)), None)
    if after is not None and before is not None and before[1] - TOLERANCE <= 0:
        return line.segment(before[1], after[0])
    raise ValueError(
        f"{Vector(point)} no está en un hueco entre material: {spans(shape, point, direction)}"
    )


def gap(shape: Shape, point: VectorLike, direction: VectorLike) -> float:
    """Hueco en `point` entre dos tramos de material a lo largo de `direction` (holgura, ranura)."""
    return gap_segment(shape, point, direction).length


def outline(shape: Shape, point: VectorLike, direction: VectorLike) -> Segment:
    """Del primer al último punto de material de la recta por `point` (un diámetro, un ancho)."""
    line = _Line(shape, point, direction)
    first = next((iv for iv in line.intervals if line.is_material(iv)), None)
    if first is None:
        raise ValueError(f"la recta por {Vector(point)} no toca el sólido")
    last = next(iv for iv in reversed(line.intervals) if line.is_material(iv))
    return line.segment(first[0], last[1])


class _Line:
    """La recta por `point` en `direction` partida por los cortes con las caras de `shape`.

    Entre dos cortes seguidos hay un intervalo que es todo material o todo vacío. Saber cuál
    cuesta un `is_inside` (lo caro de medir), así que cada medida pregunta solo por los
    intervalos que necesita, y solo a los sólidos cuya caja contiene el punto.
    """

    # Margen de la caja de cada sólido: solo descarta sólidos, nunca decide que hay material.
    BOX_MARGIN = 1e-3  # mm

    def __init__(self, shape: Shape, point: VectorLike, direction: VectorLike):
        self.axis = Axis(point, direction)
        hits = shape.find_intersection_points(self.axis)
        params = sorted(
            {round((hit - self.axis.position).dot(self.axis.direction), 6) for hit, _ in hits}
        )
        self.intervals = list(zip(params, params[1:], strict=False))
        # La caja no óptima es rápida y envuelve al sólido (puede sobrar, nunca faltar).
        self._solids = [(solid, solid.bounding_box(optimal=False)) for solid in shape.solids()]
        self._known: dict[tuple[float, float], bool] = {}

    def is_material(self, interval: tuple[float, float]) -> bool:
        if interval not in self._known:
            middle = self.at((interval[0] + interval[1]) / 2)
            self._known[interval] = any(
                self._in_box(box, middle) and _is_inside(solid, middle)
                for solid, box in self._solids
            )
        return self._known[interval]

    def at(self, param: float) -> Vector:
        return self.axis.position + self.axis.direction * param

    def segment(self, start: float, end: float) -> Segment:
        return Segment(self.at(start), self.at(end))

    @classmethod
    def _in_box(cls, box, point: Vector) -> bool:
        m = cls.BOX_MARGIN
        return (
            box.min.X - m <= point.X <= box.max.X + m
            and box.min.Y - m <= point.Y <= box.max.Y + m
            and box.min.Z - m <= point.Z <= box.max.Z + m
        )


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


# Cargar el clasificador de un sólido es lo caro de `Solid.is_inside` (decenas de ms en una
# placa con agujeros); preguntarle por un punto, microsegundos. Se guardan los últimos usados.
_CLASSIFIERS: OrderedDict[int, tuple[Solid, BRepClass3d_SolidClassifier]] = OrderedDict()
_CLASSIFIER_CACHE_SIZE = 64


def _is_inside(solid: Solid, point: Vector) -> bool:
    """Lo mismo que `Solid.is_inside(point)`, reutilizando el clasificador del sólido."""
    key = hash(solid)
    cached = _CLASSIFIERS.get(key)
    if cached is None or not cached[0].is_same(solid):
        cached = (solid, BRepClass3d_SolidClassifier(solid.wrapped))
        _CLASSIFIERS[key] = cached
        if len(_CLASSIFIERS) > _CLASSIFIER_CACHE_SIZE:
            _CLASSIFIERS.popitem(last=False)
    else:
        _CLASSIFIERS.move_to_end(key)
    classifier = cached[1]
    classifier.Perform(gp_Pnt(point.X, point.Y, point.Z), TOLERANCE)
    return classifier.State() == TopAbs_IN or classifier.IsOnAFace()


def _closest_on_axis(axis: Axis, point: Vector) -> Vector:
    offset = (point - axis.position).dot(axis.direction)
    return axis.position + axis.direction * offset
