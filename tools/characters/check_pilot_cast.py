"""Run the V9 boarding state machine against the installed Ozz cast without a GPU.

Build Release x64 first, then run python tools/characters/check_pilot_cast.py.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

from check_player_source import ROOT, compile_probe

CHECK = r"""
#define NOMINMAX
#include <d3d12.h>
#include <DirectXMath.h>
#include <wrl.h>
#include <memory>
#include <vector>
#include <cstdio>
#include <stdexcept>
#include <filesystem>
#include "PlayerBody.h"
#include "Gameplay.h"
#define private public
#include "Characters.h"
#undef private
#include "CharacterSequences.cpp"
#include "ozz/base/io/archive.h"
#include "ozz/base/io/stream.h"

Characters::Characters() : mImpl(std::make_unique<Impl>()) {}
Characters::~Characters() = default;

// Capture placement and motion history without mapping the GPU skinning buffers.
void Characters::UploadPose(Actor& a, size_t i, bool, FXMMATRIX model, CXMMATRIX viewProj) {
    XMStoreFloat4x4(&mInstancePtr[i].currModel, XMMatrixTranspose(model));
    XMStoreFloat4x4(&a.prevClipModel, model * viewProj);
    a.hasPrev = true;
}

void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

template<class T> void load(const std::filesystem::path& path, std::unique_ptr<T>& asset) {
    ozz::io::File file(path.u8string().c_str(), "rb");
    require(file.opened(), "missing Ozz asset");
    ozz::io::IArchive archive(&file);
    require(archive.TestTag<T>(), "invalid Ozz asset");
    asset = std::make_unique<T>();
    archive >> *asset;
}

int wmain(int argc, wchar_t** argv) try {
    require(argc == 2, "expected a character bank path");
    const std::filesystem::path bank(argv[1]);
    Characters cast;
    size_t joints = 0, soa = 0;
    for (unsigned i = 0; ; ++i) {
        const auto id = std::to_string(i);
        const auto skel = bank / ("skel_" + id + ".ozz");
        if (!std::filesystem::exists(skel)) break;
        cast.mModels.emplace_back();
        auto& m = cast.mModels.back();
        load(skel, m.skeleton);
        int slot = 0;
        for (auto clip : {"idle", "walk", "talk", "sit_idle", "sit_talk"})
            load(bank / ("anim_" + id + "_" + clip + ".ozz"), m.clips[slot++]);
        joints = std::max(joints, size_t(m.skeleton->num_joints()));
        soa = std::max(soa, size_t(m.skeleton->num_soa_joints()));
    }
    auto& p = *cast.mImpl;
    p.locals.resize(soa); p.localsA.resize(soa); p.localsB.resize(soa); p.models.resize(joints);
    cast.LoadSequences(bank.wstring(), UINT(cast.mModels.size()));
    const auto id = Gameplay::SequenceId::ShuttleBoarding;
    const auto leave = Gameplay::SequenceId::ShuttleDisembark;
    const auto n = cast.mActors.size();
    require(n == 9 && cast.SequenceState(id).total == n, "unexpected V9 manifest");
    require(std::count_if(cast.mActors.begin(), cast.mActors.end(),
        [](const auto& actor) { return actor.isPilot; }) == 1, "expected one pilot role");

    // Keep the real animation and placement paths. No skin palette is required.
    std::vector<Characters::InstanceGpu> instances(n);
    cast.mInstancePtr = instances.data();
    constexpr double dt = 1. / 30.;
    for (int take : {-1, 0, 60}) {
        cast.ResetSequence(id);
        require(!cast.SequenceState(id).done, "boarding reset did not release the station");
        Gameplay game;
        Characters::SequenceFrame seq;
        seq.left = {1,0,0}; seq.back = {0,1,0}; seq.up = {0,0,1};
        auto tick = [&](bool claimed) {
            const auto& state = game.State(id);
            seq.phase = state.phase;
            seq.clock = state.clock;
            double distance = 1e30;
            XMFLOAT3 centre{};
            UINT visible = 0, expected = 0;
            for (size_t i = 0; i < n; ++i) {
                cast.UpdateSequenceActor(i, dt, true, {0, -4.05, -.20}, seq.left, seq.back, seq.up,
                    XMMatrixIdentity(), seq, distance, centre, visible);
                const auto& actor = cast.mActors[i];
                const bool hidden = claimed && actor.isPilot;
                require(actor.pilotClaimed == hidden, "wrong actor removed from the cast");
                if (hidden) require(!actor.hasPrev && instances[i].currModel._22 == 0,
                                    "duplicate pilot retained geometry or motion");
                if (hidden || (actor.boardPhase == 3 && actor.sitBlend >= .99f)) ++expected;
            }
            const auto progress = cast.SequenceState(id);
            require(progress.total == n && progress.done == expected, "wrong boarding count");
            if (seq.shuttleValid && seq.phase != Gameplay::SequencePhase::Dormant)
                require(visible == n - unsigned(claimed), "wrong number of visible actors");
            return game.SyncProgress(id, progress.done, progress.total);
        };
        seq.playerPilot = true;
        seq.shuttleValid = true;
        require(!tick(false), "dormant cast advanced");
        game.Trigger(id);
        seq.shuttleValid = false;
        require(!tick(false), "absent shuttle advanced");
        seq.shuttleValid = true;
        seq.playerPilot = take == 0;
        require(!tick(take == 0), "hatch opened early");
        unsigned notices = 0;
        for (int frame = 0; frame < 3000 && !notices; ++frame) {
            const bool claimed = take >= 0 && frame >= take;
            // Keep the reservation through camera changes even after the input flag drops.
            seq.cockpitCamera = seq.playerPilot = frame == take;
            game.Advance(id, dt, true);
            notices += tick(claimed);
        }
        require(notices == 1 && game.State(id).done == n, "boarding did not complete");
        require(cast.ReservedPassengerSeats()==V9Seats::All, "a passenger chair is double-bookable");
        cast.ResetSequence(leave);
        for (int frame = 0; frame < 3000; ++frame) {
            seq.leaveClock = frame * dt;
            require(!tick(take >= 0), "repeated completion event");
            if (std::all_of(cast.mActors.begin(), cast.mActors.end(), [](const auto& a) {
                return a.isPilot || a.boardPhase == 6;
            })) break;
        }
        require(cast.SequenceState(id).done == 1, "pilot lost during passenger exit");
        require(cast.ReservedPassengerSeats()==0, "passengers left occupied seats behind");
        for (const auto& a : cast.mActors)
            if (!a.isPilot) require(a.boardPhase == 6, "passenger stranded aboard");
        std::printf("V9 %s: 9 roles, 8 passengers returned, one completion event.\n",
            take < 0 ? "scripted" : take == 0 ? "player" : "mid-boarding handover");
    }
    cast.ResetSequence(id);
    require(!cast.SequenceState(id).done, "final station reset failed");
    return 0;
} catch (const std::exception& e) {
    std::fprintf(stderr, "%s\n", e.what());
    return 1;
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path, default=ROOT / "assets/banks/personnages")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        probe = compile_probe(Path(work), CHECK)
        subprocess.run([probe, args.bank.resolve()], check=True)


if __name__ == "__main__":
    main()
