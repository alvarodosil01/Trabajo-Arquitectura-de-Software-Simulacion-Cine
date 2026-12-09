import uuid

class Pelicula: 
    """Clase para cualquier película existente en cartelera"""
    def __init__(self, nombre: str, duracion : int, genero : str, sinopsis=None, poster_url=None, trailer_url=None) -> None :
        self.id: str = str(uuid.uuid4())
        self.nombre: str = nombre
        self.duracion : int = duracion
        self.genero : str = genero
        self.sinopsis = sinopsis
        self.poster_url = poster_url
        self.trailer_url = trailer_url
    
    def __str__(self) -> str :
        return f'La película {self.nombre} es del género {self.genero} y dura {self.duracion} minutos'