import asyncio
import hashlib

import pytest

from app.core.errors import ApiError
from app.modules.hook import hookfiles


async def slow(data: bytes, step: int = 10):
    for i in range(0, len(data), step):
        await asyncio.sleep(0)  # cede el control: la otra subida avanza entre trozos
        yield data[i : i + step]


def test_parallel_uploads_of_one_game_respect_the_staging_cap(tmp_path):
    game_root = tmp_path / "staging" / "g"
    data = b"x" * 60
    sha = hashlib.sha256(data).hexdigest()

    def up(dev, rel):
        return hookfiles.receive_file(
            game_root / dev, rel, 60, sha, 0, slow(data), 1000, game_root=game_root, cap_bytes=100
        )

    async def main():
        return await asyncio.gather(up("d1", "a.sav"), up("d2", "b.sav"), return_exceptions=True)

    res = asyncio.run(main())
    ok = [r for r in res if isinstance(r, dict)]
    bad = [r for r in res if isinstance(r, ApiError)]
    assert len(ok) == 1 and ok[0]["complete"] is True
    assert len(bad) == 1 and bad[0].status_code == 413 and bad[0].detail["code"] == "err.hook.staging_full"
    assert hookfiles._staged == {}
    assert hookfiles.dir_bytes(game_root) <= 100


def test_reservation_is_released_after_an_error(tmp_path):
    game_root = tmp_path / "staging" / "g"

    async def main():
        with pytest.raises(ApiError):  # sha incorrecto
            await hookfiles.receive_file(
                game_root / "d", "a.sav", 5, "0" * 64, 0, slow(b"12345"), 1000, game_root=game_root, cap_bytes=100
            )

    asyncio.run(main())
    assert hookfiles._staged == {}


def test_empty_file_leaves_no_reservation(tmp_path):
    game_root = tmp_path / "staging" / "g"
    sha = hashlib.sha256(b"").hexdigest()
    out = asyncio.run(
        hookfiles.receive_file(game_root / "d", "e", 0, sha, 0, slow(b""), 10, game_root=game_root, cap_bytes=100)
    )
    assert out["complete"] and hookfiles._staged == {}


def test_reservation_is_released_on_413_and_disconnect(tmp_path):
    game_root = tmp_path / "staging" / "g"
    sha = hashlib.sha256(b"x" * 60).hexdigest()

    async def broken():
        yield b"x" * 10
        raise RuntimeError("desconexión")

    async def main():
        with pytest.raises(ApiError) as e:  # no cabe: 413 sin reservar nada
            await hookfiles.receive_file(
                game_root / "d", "a.sav", 60, sha, 0, slow(b"x" * 60), 1000, game_root=game_root, cap_bytes=50
            )
        assert e.value.status_code == 413
        with pytest.raises(RuntimeError):  # corte a mitad: el `finally` libera lo que falta
            await hookfiles.receive_file(
                game_root / "d", "b.sav", 60, sha, 0, broken(), 1000, game_root=game_root, cap_bytes=100
            )

    asyncio.run(main())
    assert hookfiles._staged == {}


def test_reservation_is_released_on_413_and_disconnect(tmp_path):
    game_root = tmp_path / "staging" / "g"
    sha = hashlib.sha256(b"x" * 60).hexdigest()

    async def broken():
        yield b"x" * 10
        raise RuntimeError("desconexión")

    async def main():
        with pytest.raises(ApiError) as e:  # no cabe: 413 sin reservar nada
            await hookfiles.receive_file(
                game_root / "d", "a.sav", 60, sha, 0, slow(b"x" * 60), 1000, game_root=game_root, cap_bytes=50
            )
        assert e.value.status_code == 413
        with pytest.raises(RuntimeError):  # corte a mitad: el `finally` libera lo que falta
            await hookfiles.receive_file(
                game_root / "d", "b.sav", 60, sha, 0, broken(), 1000, game_root=game_root, cap_bytes=100
            )

    asyncio.run(main())
    assert hookfiles._staged == {}
