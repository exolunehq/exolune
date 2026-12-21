// D3DAppBench.cpp - D3DApp's benches (D3DApp.h, tools/banc_*.py): the batch's jobs and their camera, the measures, the
// captures and the files written beside them.
#include "D3DApp.h"
#include "PlanetYear.h"
#include "GpuHelpers.h"
#include <algorithm>
#include <cstdio>
#include <fstream>
#include <sstream>

namespace
{
    // Writes an RGBA8 image as a 32-bit BMP.
    void SaveBmp(const std::wstring& path, const BYTE* rgba, UINT width, UINT height, UINT rowPitch)
    {
        std::vector<BYTE> bgra(size_t(width) * height * 4);
        for (UINT y = 0; y < height; ++y)
            for (UINT x = 0; x < width; ++x) {
                const BYTE* in = rgba + size_t(y) * rowPitch + x * 4;
                BYTE* out = &bgra[(size_t(y) * width + x) * 4];
                out[0] = in[2]; out[1] = in[1]; out[2] = in[0]; out[3] = 255;
            }
        BITMAPINFOHEADER info = {};
        info.biSize = sizeof(info);
        info.biWidth = LONG(width);
        info.biHeight = -LONG(height); // top-down
        info.biPlanes = 1;
        info.biBitCount = 32;
        info.biCompression = BI_RGB;
        BITMAPFILEHEADER file = {};
        file.bfType = 0x4D42; // "BM"
        file.bfOffBits = sizeof(file) + sizeof(info);
        file.bfSize = DWORD(file.bfOffBits + bgra.size());
        FILE* f = nullptr;
        if (_wfopen_s(&f, path.c_str(), L"wb") != 0 || !f) throw std::runtime_error("Cannot open BMP output.");
        const bool ok = fwrite(&file, sizeof(file), 1, f) == 1 && fwrite(&info, sizeof(info), 1, f) == 1
            && fwrite(bgra.data(), 1, bgra.size(), f) == bgra.size();
        const int closed = fclose(f);
        if (!ok || closed) throw std::runtime_error("Cannot write BMP output (disk full?).");
    }
}

// The batch's jobs, MYPLANETENGINE_BATCH, one per line. A job that gives no face factor takes mFaceFactor's.
void D3DApp::ReadBatch() {
    if (!mSettings.batch) return;
    std::wifstream jobs(mSettings.batchPath.c_str());
    for (std::wstring line; std::getline(jobs, line);) {
        std::wistringstream fields(line);
        BatchJob job{};
        std::wstring name;
        if (!(fields >> job.path >> name)) continue;
        if (name == L"route" || name == L"pose") {
            job.simulate = name == L"route";
            if (!(fields >> job.route) || !job.route || job.route > mTests.size()) continue;
            std::wstring variant;
            if (fields >> variant) {
                if (!job.simulate || (variant!=L"inside" && variant!=L"inside-control" && variant!=L"inside-fleet" &&
                                      variant!=L"chase" && variant!=L"chase-control"))
                    throw std::runtime_error("Invalid flight comparison");
                job.hullPair=true;
                job.chase=variant==L"chase" || variant==L"chase-control";
                job.hideHull=variant==L"inside-control" || variant==L"chase-control";
                job.hideParked=variant==L"inside-fleet";
            }
            mBatch.push_back(job);
            continue;
        }
        if (fields >> job.height >> job.latitude >> job.longitude >> job.pitchDown >> job.heading) {
            if (!(fields >> job.faceFactor)) job.faceFactor = mFaceFactor;
            else fields.clear();
            double extra0 = 0.0, extra1 = 0.0, extra2 = 0.0;
            if (fields >> extra0) {
                if (fields >> extra1) {
                    if (fields >> extra2) {
                        job.weatherTime = extra0;
                        job.sunLatitude = extra1;
                        job.sunLongitude = extra2;
                        job.sun = true;
                        int month;
                        if (fields >> month && month >= 1 && month <= 12) job.month = month;
                    }
                    else {
                        job.sunLatitude = extra0;
                        job.sunLongitude = extra1;
                        job.sun = true;
                    }
                }
                else {
                    fields.clear();
                    job.weatherTime = extra0;
                }
            }
            job.view = DiagnosticView(name.c_str());
            mBatch.push_back(job);
        }
    }
}

// The job's frame that is captured: after the settling, the plants' warm-up and samples, or the smoothing's.
UINT D3DApp::BatchCaptureFrame() const {
    return BatchSettle + (mPlanetFoliage.Enabled() ? mSettings.foliageWarm + mSettings.foliageSamples : mTaa ? BatchWarm : 2);
}

// Batch capture, as the frame starts: the job's view; its camera re-placed above the ground under it while that ground
// settles, from the previous job's and the mesh's coarser cells; then the smoothing starts afresh. False when the
// batch is over: the window is closed.
bool D3DApp::BeginBatchFrame() {
    if (mSettings.batch && mBatch.empty()) {
        DestroyWindow(mhMainWnd);
        return false;
    }
    if (!mBatch.empty()) {
        const BatchJob& job = mBatch[mBatchIndex];
        if (job.route) {
            if (!mBatchFrame) {
                mFoliageFadeFrame = 0;
                mPlanetPlantPlacement.Reset();
                mPlanetFoliageSamples.clear();
                if (job.hullPair) mWeatherTime=mSettings.weatherTime;
                GoToTest(job.route - 1);
                if (job.chase) SetView(View::Chase);
                mBatchOrigin = mShipPos;
                mHistoryValid = mTerrainHistoryValid = false;
                mTerrainTemporalFrame = 0;
            }
            ++mBatchFrame;
            return true;
        }
        const double* motion = mSettings.batchMotion;
        if (job.weatherTime >= 0.0) mWeatherTime = job.weatherTime;
        if (mBatchFrame == 0) {
            mFoliageFadeFrame=0; // identical capture frames use the same temporal dither, regardless of preceding jobs
            mPlanetPlantPlacement.Reset(); // a new place: the plants' kept ground starts again
            mPlanetFoliageSamples.clear();
            mDiagnosticView = job.view;
            const TestView* routeView = mSettings.firstTest > 0 && mSettings.firstTest <= mTests.size()
                                      ? &mTests[mSettings.firstTest-1] : nullptr;
            const int month = job.month ? job.month : (routeView ? routeView->month : 0);
            mYearDay = month ? PlanetYear::MidMonth(month) : mStartYearDay;
            mFaceFactor = job.faceFactor;
            mSunDir = job.sun ? LatLonToDir(job.sunLatitude, job.sunLongitude)
                    : routeView && routeView->sun ? LatLonToDir(routeView->sunLatitude, routeView->sunLongitude) : mStartSunDir;
            if (!job.sun && mOrbitalSun) UpdateSeasonSun();
            mTaa = mSettings.taa;
        }
        if (mBatchFrame < BatchSettle)
            PlaceCamera(job.latitude, job.longitude, job.pitchDown, job.heading, mGroundHeight + job.height);
        else if (motion[0] != 0.0 || motion[1] != 0.0 || motion[2] != 0.0 || motion[3] > 1.0 || motion[5] != 0.0) {
            // The motion check (docs/optimisation.md): the camera reaches the job's pose, turning, flying north and
            // descending, and the weather runs up to the job's time, then holds still until the capture; what is
            // temporal is then captured in motion, or as it settles.
            const UINT capture = BatchCaptureFrame();
            const double left = std::max(double(capture) - motion[4] - double(mBatchFrame + 1), 0.0);
            const double height = job.height * std::pow(std::max(motion[3], 1.0), left);
            // Fly north by degrees or by the scripted fraction of the job's height per frame.
            const double north = motion[1] + motion[5] * job.height / PlanetRadius * 180.0 / XM_PI;
            PlaceCamera(job.latitude - north * left, job.longitude, job.pitchDown,
                job.heading - motion[0] * left, mGroundHeight + height);
            mWeatherTime = std::max(job.weatherTime, 0.0) - motion[2] * left;
        }
        if (mBatchFrame == 0 || mBatchFrame == BatchSettle)
        {
            mHistoryValid = false;
            mTerrainHistoryValid = false;
            mTerrainTemporalFrame = 0;
        }
        ++mBatchFrame;
    }
    return true;
}

// The batch's measures, as the frame ends: the CPU's (D3DApp.h, PerfPasses), then every pass's summed over the job's
// samples, after the settling and the plants' warm-up.
void D3DApp::SumBatchTimes(const SlotMeta& meta) {
    if (mSettings.batch) {
        auto cpuMs = [&](LARGE_INTEGER a, LARGE_INTEGER b) { return 1000.0 * double(b.QuadPart - a.QuadPart) / mFrequency.QuadPart; };
        for (UINT i = 0; i < 4; ++i) mPerfLast[PerfGpu + i] = cpuMs(meta.cpuMarks[i], meta.cpuMarks[i + 1]);
        mPerfLast[PerfGpu + 4] = mPerfPresent.QuadPart ? cpuMs(mPerfPresent, meta.cpuMarks[3]) : 0.0;
        mPerfPresent = meta.cpuMarks[3];
    }
    if (mPlanetFoliage.Enabled() && meta.isBatch && meta.batchSample)
        mPlanetFoliageSamples.push_back({ mFoliagePlaceMs, mFoliageDrawMs, mFrameGpuMs, mPlantPlacementMs, mHiZBuildMs, mHiZCullMs, meta.usePlantHiZ });
    if (meta.isBatch && meta.batchReset) {
        std::fill_n(mPerfSum, PerfPasses, 0.0);
        std::fill_n(mSubperfSum, SubperfCount, 0.0);
        mPerfFrames = 0;
        mPerfSamples.clear();
        mPerfSamples.reserve(mSettings.foliageSamples);
    }
    if (meta.isBatch && meta.batchSample) {
        for (UINT i = 0; i < PerfPasses; ++i) mPerfSum[i] += mPerfLast[i];
        for (UINT i = 0; i < SubperfCount; ++i) mSubperfSum[i] += mSubperfLast[i];
        std::array<double, PerfPasses + 11> row;
        std::copy_n(mPerfLast, PerfPasses, row.begin());
        row[PerfPasses] = mPerfScreenLast;
        std::copy_n(mPerfScreenParts, 6, row.begin() + PerfPasses + 1);
        std::copy_n(mPerfTerrainParts, 4, row.begin() + PerfPasses + 7);
        mPerfSamples.push_back(row);
        ++mPerfFrames;
    }
}

// The frame captured, once it has run: the image, and for a batch job the files the benches read beside it; then the
// next job, or the window closed.
void D3DApp::SaveCapture(bool batchCapture, UINT trembleIndex) {
    BYTE* pixels = nullptr;
    // The last row need not include its pitch padding in GetCopyableFootprints' allocation.
    // Mapping pitch * height could exceed the buffer for window widths not aligned to 64 pixels.
    CD3DX12_RANGE captureRange(0, SIZE_T(mCaptureBuffer->GetDesc().Width));
    if (!mCine.empty() || mFlightTake.Connected()) {
        Check(mCaptureBuffer->Map(0, &captureRange, reinterpret_cast<void**>(&pixels)), "Cine capture map failed.");
        wchar_t name[64]; swprintf_s(name, L"\\frame_%05u.bmp", mCineIndex);
        try {
            if (mCineVideo) mCineVideo->Push(pixels + mCaptureFootprint.Offset, mCaptureFootprint.Footprint.RowPitch);
            else SaveBmp(mSettings.cineOut + name, pixels + mCaptureFootprint.Offset, mClientWidth, mClientHeight, mCaptureFootprint.Footprint.RowPitch);
            if (mFlightAudio && mAudioReady) {
                float stereo[800 * 2] = {};
                mAudio.Render(stereo, 800);
                mFlightAudio->Write(stereo, 800);
            }
        } catch (...) { const CD3DX12_RANGE noWrite(0,0); mCaptureBuffer->Unmap(0, &noWrite); throw; }
        const CD3DX12_RANGE noWrite(0,0); mCaptureBuffer->Unmap(0, &noWrite);
        return;
    }
    if (SUCCEEDED(mCaptureBuffer->Map(0, &captureRange, reinterpret_cast<void**>(&pixels)))) {
        std::wstring path = batchCapture ? mBatch[mBatchIndex].path : mSettings.capturePath;
        if (trembleIndex) {
            wchar_t suffix[16];
            swprintf_s(suffix, L"_%03u.bmp", trembleIndex);
            path = mSettings.tremblePath + suffix;
        }
        SaveBmp(path, pixels + mCaptureFootprint.Offset, mClientWidth, mClientHeight,
            mCaptureFootprint.Footprint.RowPitch);
        if (mScreenCaptureBuffer && mConstants->screenRelief.z > 0.0f) {
            const UINT dimensions[] = { UINT(mConstants->screenRelief.x), UINT(mConstants->screenRelief.y), 16u };
            const SIZE_T bytes = SIZE_T(ScreenSampleBytes) * dimensions[0] * dimensions[1];
            void* fields = nullptr;
            const CD3DX12_RANGE range(0, bytes), noWrite(0, 0);
            Check(mScreenCaptureBuffer->Map(0, &range, &fields), "Screen field capture map failed.");
            FILE* file = nullptr;
            if (_wfopen_s(&file, (path + L".screen").c_str(), L"wb") == 0 && file) {
                fwrite(dimensions, sizeof(UINT), 3, file);
                fwrite(fields, 1, bytes, file);
                fclose(file);
            }
            mScreenCaptureBuffer->Unmap(0, &noWrite);
        }
        mPlanetFoliage.SaveStats(path, mFoliagePlaceMs, mFoliageDrawMs, mFrameGpuMs, mPlanetFoliageSamples);
        mCity.SaveStats(path);
        {
            FILE* contactFile=nullptr;
            if (_wfopen_s(&contactFile,(path+L".local-contacts.json").c_str(),L"wb")==0 && contactFile) {
                const bool active=mLocalContactsEnabled && mDiagnosticView<=0.5f && !mWireframe;
                fprintf(contactFile,"{\"enabled\":%s,\"half_width\":%d,\"half_height\":%d,\"radius_m\":1.2,\"sun_ray_m\":1.28,\"range_m\":192,\"history\":false}\n",active?"true":"false",(mClientWidth+1)/2,(mClientHeight+1)/2);
                fclose(contactFile);
            }
            FILE* filterFile=nullptr;
            if (_wfopen_s(&filterFile,(path+L".foliage-filter.json").c_str(),L"wb")==0 && filterFile) {
                fprintf(filterFile,"{\"temporal_aa\":%s,\"temporal_weight\":%.6f,\"coverage_frames\":%u,\"coverage_sequence\":\"%s\",\"observer_canopy\":%.8f}\n",TemporalAA()?"true":"false",mConstants->taa.x,TemporalAA()?64u:1u,mSettings.foliageWhiteNoise?"white-control":"sobol3",mConstants->camPlane.w);
                fclose(filterFile);
            }
        }
        if (batchCapture) { // the title and this frame's objects, for the benches, at <capture>.txt
            char utf8[2048];
            std::wstring batchSidecar = mTitle + ObjectStatsText();
            wchar_t gpuSummary[128];
            swprintf_s(gpuSummary, L"\r\nGPU frame %.2f ms | GPU nuages+air %.2f ms", mGpuFrameLastMs, mCloudPassLastMs);
            batchSidecar += gpuSummary;
            const int length = WideCharToMultiByte(CP_UTF8, 0, batchSidecar.c_str(), -1, utf8, sizeof(utf8),
                                                   nullptr, nullptr);
            FILE* f = nullptr;
            if (length > 0 && _wfopen_s(&f, (path + L".txt").c_str(), L"wb") == 0 && f) {
                fwrite(utf8, 1, length - 1, f);
                if (mShoreReview != ShoreReview::Off) {
                    FaceVertex* nadir = nullptr;
                    CD3DX12_RANGE range(0, sizeof(FaceVertex));
                    if (SUCCEEDED(mReadbackBuffer->Map(0, &range, reinterpret_cast<void**>(&nadir)))) {
                        fprintf(f, "\r\nshore_nadir bed_m=%.3f stage_m=%.3f wet=%.3f edge_m=%.3f mobile=%.3f",
                                nadir->elevation, nadir->water.w, nadir->waterCoverage, nadir->waterDistance, nadir->barMobility);
                        CD3DX12_RANGE noWrite(0, 0);
                        mReadbackBuffer->Unmap(0, &noWrite);
                    }
                }
                fclose(f);
            }
            // Each pass's mean time over the job's samples, ms, at <capture>.perf (tools/banc_perf.py).
            if (mBatch[mBatchIndex].route && _wfopen_s(&f, (path + L".route.json").c_str(), L"wb") == 0 && f) {
                fprintf(f, "{\"row\":%u,\"simulate\":%s,\"cockpit\":%s,\"walk\":%s,\"displacement_m\":%.4f,\"speed_mps\":%.4f,"
                    "\"chase\":%s,\"hide_hull\":%s,\"hide_parked\":%s,\"camera\":[%.12g,%.12g,%.12g],\"forward\":[%.12g,%.12g,%.12g],"
                    "\"up\":[%.12g,%.12g,%.12g],\"weather\":%.10g}\n",
                    mBatch[mBatchIndex].route, SimulatedRoute()?"true":"false",
                    mView==View::Cockpit?"true":"false",mView==View::Walk?"true":"false",
                    Length(mShipPos-mBatchOrigin),Length(mShipVelocity),
                    mView==View::Chase?"true":"false",mBatch[mBatchIndex].hideHull?"true":"false",
                    mBatch[mBatchIndex].hideParked?"true":"false",
                    mCamPos.x,mCamPos.y,mCamPos.z,mCamForward.x,mCamForward.y,mCamForward.z,mCamUp.x,mCamUp.y,mCamUp.z,mWeatherTime);
                fclose(f);
            }
            if (_wfopen_s(&f, (path + L".perf").c_str(), L"wb") == 0 && f) {
                for (UINT i = 0; i < PerfPasses; ++i) fprintf(f, "%.4f ", mPerfSum[i] / std::max(mPerfFrames, 1u));
                fprintf(f, "%u\n", mPerfFrames);
                fclose(f);
            }
            if (_wfopen_s(&f, (path + L".subperf.json").c_str(), L"wb") == 0 && f) {
                static const char* kSubNames[SubperfCount] = {
                    "mesh_primary", "mesh_nadir_extra", "terrain_fold", "terrain_horizon_only",
                    "obj_forest_build", "obj_candidates", "obj_placement",
                    "plant_clear", "plant_cull", "plant_scan1", "plant_compact_clear", "plant_ground_miss", "plant_heavy", "plant_scan2_scatter",
                    "shad_other", "shad_foliage_c0", "shad_obj_c0", "shad_c1", "opaque_pre_terrain", "terrain_depth",
                    "draw_rocks", "draw_tufts", "draw_deadwood", "draw_outcrops",
                    "foliage_mesh_depth", "foliage_mesh_shade", "foliage_hiz_build", "foliage_hiz_cull", "foliage_impostors",
                    "terrain_contour_sort", "terrain_rings_shade", "terrain_face_contour", "terrain_face_fast",
                    "aux_chars_birds_cel", "aux_contacts", "aux_water_ssr",
                    "cloud_half", "cloud_trace", "cloud_resolve",
                    "post_particles", "post_glare", "post_galaxy", "post_stars", "post_overlay_weather", "post_adaptation", "post_tonemap",
                    "char_skin_shadow", "ship_shadow", "city_shadow", "ship_opaque", "city_opaque",
                    "characters", "particles_only", "city_glass", "ship_weather_glass"
                };
                const double inv = 1.0 / double(std::max(mPerfFrames, 1u));
                fprintf(f, "{\n");
                for (UINT i = 0; i < SubperfCount; ++i)
                    fprintf(f, "  \"%s\": %.4f%s\n", kSubNames[i], mSubperfSum[i] * inv, i + 1 < SubperfCount ? "," : "");
                fprintf(f, "}\n");
                fclose(f);
            }
            // Keep every measured frame: an average conceals stalls. Buffer in memory; write only after sampling.
            if (_wfopen_s(&f, (path + L".frames.csv").c_str(), L"wb") == 0 && f) {
                fprintf(f, "mer_fft,terrain_calc,objets_place,plantes_place,copies,feuillage_tri,terrain_dessin,"
                    "objets_dessin,feuillage_dessin,nuages_aux,nuages_trace,atmosphere,post,total,"
                    "cpu_prep,cpu_liste,cpu_present,cpu_attente,cadence,gpu_inactif,relief_ecran,"
                    "ecran_sol,ecran_rivieres,ecran_args,ecran_repli,ecran_fin,ecran_reste,"
                    "terrain_maillage,terrain_horizon,terrain_fin,terrain_normales\n");
                for (const auto& row : mPerfSamples) {
                    for (UINT i = 0; i < row.size(); ++i) fprintf(f, i ? ",%.6f" : "%.6f", row[i]);
                    fprintf(f, "\n");
                }
                fclose(f);
            }
            // Each object drawn, stones then tufts: its seed, which names it, its width on screen (px) and its place on
            // screen (-1 to 1), at <capture>.objets, four floats each. In the census, every candidate's record as it
            // is, at <capture>.recensement.
            ObjectInstance* objects = nullptr;
            const UINT count = mSettings.objectCensus ? std::min(mObjectStats[Evaluated], ObjectCandidates) : ObjectCapacity;
            CD3DX12_RANGE objectsRange(0, sizeof(ObjectInstance) * count);
            if (mObjectInstancesReadback && SUCCEEDED(mObjectInstancesReadback->Map(0, &objectsRange, reinterpret_cast<void**>(&objects)))) {
                std::vector<float> rows;
                const float pixelAngle = 2.0f * std::tan(XMConvertToRadians(60.0f) * 0.5f) / float(mClientHeight);
                std::vector<UINT> drawn;
                for (UINT i = 0; i < std::min(mObjectStats[DrawInstances], ObjectClassCapacity); ++i) drawn.push_back(i);
                for (UINT i = 0; i < std::min(mObjectStats[TuftInstances], ObjectClassCapacity); ++i) drawn.push_back(ObjectClassCapacity + i);
                for (const UINT i : drawn) {
                    const ObjectInstance& o = objects[i];
                    const XMVECTOR p = XMLoadFloat3(&o.pos);
                    XMFLOAT2 screen;
                    XMStoreFloat2(&screen, XMVector3TransformCoord(p, mPrevViewProj));
                    float seed;
                    memcpy(&seed, &o.seed, sizeof(seed));
                    rows.insert(rows.end(), { seed, o.size / (XMVectorGetX(XMVector3Length(p)) * pixelAngle), screen.x, screen.y });
                }
                if (mSettings.objectCensus && _wfopen_s(&f, (path + L".recensement").c_str(), L"wb") == 0 && f) {
                    fwrite(objects, sizeof(ObjectInstance), count, f);
                    fclose(f);
                }
                else if (!mSettings.objectCensus && _wfopen_s(&f, (path + L".objets").c_str(), L"wb") == 0 && f) {
                    fwrite(rows.data(), sizeof(float), rows.size(), f);
                    fclose(f);
                }
                // And the plants, before they are sorted by model, at <capture>.plantes: their seed and place.
                if (!mSettings.objectCensus && mPlanetFoliage.Enabled() && mSettings.objectList &&
                    _wfopen_s(&f, (path + L".plantes").c_str(), L"wb") == 0 && f) {
                    const UINT counts[2] = { std::min(mObjectStats[PlantInstances], ObjectClassCapacity),
                                             std::min(mObjectStats[PlantCoarseInstances], ObjectClassCapacity) };
                    struct PlantRecord { UINT seed; XMFLOAT3 pos; };
                    static_assert(sizeof(PlantRecord) == 16, "Unexpected plant export layout.");
                    std::vector<PlantRecord> plants; plants.reserve(size_t(counts[0]) + counts[1]);
                    for (UINT group = 0; group < 2; ++group) for (UINT i = 0; i < counts[group]; ++i) {
                        const ObjectInstance& plant = objects[(2 + group) * ObjectClassCapacity + i];
                        plants.push_back({ plant.seed, plant.pos });
                    }
                    fwrite("FOLPLN01", 1, 8, f);
                    fwrite(counts, sizeof(UINT), 2, f);
                    fwrite(plants.data(), sizeof(PlantRecord), plants.size(), f);
                    fclose(f);
                    // Optional full deformation witness, batch only. Keep the
                    // compact public position stream unchanged.
                    if (GetEnvironmentVariableW(L"MYPLANETENGINE_PLANT_INSTANCES", nullptr, 0) > 0 &&
                        _wfopen_s(&f, (path + L".plant-instances").c_str(), L"wb") == 0 && f) {
                        static_assert(sizeof(ObjectInstance) == 64, "Unexpected plant instance layout.");
                        const XMFLOAT4 planetOffset = { mConstants->camPlane.x, mConstants->camPlane.y,
                            mConstants->faceParams.y + mConstants->faceParams.z, pixelAngle };
                        XMFLOAT4X4 projection;
                        XMStoreFloat4x4(&projection, mPrevViewProj);
                        fwrite("FOLPLC01", 1, 8, f);
                        fwrite(counts, sizeof(UINT), 2, f);
                        fwrite(&planetOffset, sizeof(planetOffset), 1, f);
                        fwrite(&projection, sizeof(projection), 1, f);
                        for (UINT group = 0; group < 2; ++group) for (UINT i = 0; i < counts[group]; ++i) {
                            ObjectInstance plant = objects[(2 + group) * ObjectClassCapacity + i];
                            if (plant.axisX.x >= 2.0f) {
                                // Classification restores this world tangent before rendering a transported plant.
                                UINT yaw;
                                memcpy(&yaw, &plant.axisX.x, sizeof(yaw));
                                const float angle = XM_2PI * float(yaw & 0x00ffffffu) / 16777216.0f;
                                const XMVECTOR up = XMVector3Normalize(XMVectorAdd(XMLoadFloat3(&plant.pos), XMLoadFloat4(&planetOffset)));
                                const XMVECTOR basis = std::abs(XMVectorGetZ(up)) < 0.9f
                                    ? XMVectorSet(0, 0, 1, 0) : XMVectorSet(1, 0, 0, 0);
                                const XMVECTOR side = XMVector3Normalize(XMVector3Cross(up, basis));
                                float sine, cosine;
                                XMScalarSinCos(&sine, &cosine, angle);
                                XMStoreFloat3(&plant.axisX, XMVectorAdd(XMVectorScale(side, cosine),
                                    XMVectorScale(XMVector3Cross(up, side), sine)));
                            }
                            fwrite(&plant, sizeof(plant), 1, f);
                        }
                        fclose(f);
                    }
                }
                const CD3DX12_RANGE nothing(0, 0);
                mObjectInstancesReadback->Unmap(0, &nothing);
            }
        }
        CD3DX12_RANGE noWrite(0, 0);
        mCaptureBuffer->Unmap(0, &noWrite);
    }
    if (batchCapture) {
        mBatchFrame = 0;
        if (++mBatchIndex == mBatch.size()) DestroyWindow(mhMainWnd);
    }
    else if (!trembleIndex || trembleIndex == mSettings.trembleFrames) DestroyWindow(mhMainWnd);
}
