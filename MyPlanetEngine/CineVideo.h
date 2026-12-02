// Pipe display frames to ffmpeg. Two buffers decouple readback from encoding.
// Authored tracks use fragmented HEVC. Live takes preserve RGB and their driver records presentation times.
#pragma once
#include <windows.h>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

class CineVideo {
public:
    CineVideo(const std::wstring& path, UINT width, UINT height, double fps, bool losslessRgb = false) : mWidth(width), mHeight(height) {
        // A keyframe and a fragment every second: after a crash the file holds whole seconds, and the render resumes there.
        wchar_t cmd[4096];
        if (losslessRgb) {
            // Preserve the display dither and RGB samples. The take driver keeps wall-time PTS for each frame.
            // MYPLANETENGINE_TAKE_CRF trades exact samples for disk: a long take at a small CRF stays visually lossless.
            wchar_t crf[16] = L"0";
            GetEnvironmentVariableW(L"MYPLANETENGINE_TAKE_CRF", crf, 16);
            swprintf_s(cmd, L"ffmpeg -v error -y -f rawvideo -pix_fmt rgb0 -s %ux%u -r %.6g -i - "
                L"-c:v libx264rgb -preset ultrafast -crf %s -bf 0 -g 60 -threads 8 -color_range pc -colorspace rgb "
                L"-color_primaries bt709 -color_trc iec61966-2-1 \"%s\"", width, height, fps, crf, path.c_str());
        } else swprintf_s(cmd, L"ffmpeg -v error -y -f rawvideo -pix_fmt rgb0 -s %ux%u -r %.6g -i - -c:v hevc_nvenc -preset p7 "
            L"-tune hq -rc vbr -cq 12 -b:v 0 -g %u -bf 0 -movflags +frag_keyframe+empty_moov+default_base_moof \"%s\"",
            width, height, fps, UINT(fps + 0.5), path.c_str());
        mPipe = _wpopen(cmd, L"wb");
        if (!mPipe) throw std::runtime_error("Cannot start ffmpeg for MYPLANETENGINE_CINE_VIDEO.");
        for (auto& b : mBuffers) b.resize(size_t(width) * height * 4);
        mThread = std::thread([this] { Write(); });
    }
    ~CineVideo() { try { Close(); } catch (...) {} }
    CineVideo(const CineVideo&) = delete;
    CineVideo& operator=(const CineVideo&) = delete;

    // Copies the frame (RGBA rows, rowPitch apart) and returns; waits only while both buffers are still being written.
    void Push(const BYTE* rgba, UINT rowPitch) {
        std::unique_lock<std::mutex> lock(mMutex);
        mCv.wait(lock, [&] { return mQueued < 2 || mFailed; });
        if (mFailed) throw std::runtime_error("ffmpeg stopped (MYPLANETENGINE_CINE_VIDEO).");
        std::vector<BYTE>& b = mBuffers[(mHead + mQueued) % 2];
        lock.unlock();
        const size_t row = size_t(mWidth) * 4;
        for (UINT y = 0; y < mHeight; ++y) memcpy(b.data() + y * row, rgba + size_t(y) * rowPitch, row);
        lock.lock();
        ++mQueued;
        mCv.notify_all();
    }

    // Writes what is queued, then waits for ffmpeg to finish the file.
    void Close() {
        if (!mPipe) return;
        { std::lock_guard<std::mutex> lock(mMutex); mDone = true; }
        mCv.notify_all();
        if (mThread.joinable()) mThread.join();
        const int code = _pclose(mPipe);
        mPipe = nullptr;
        if (code != 0 || mFailed) throw std::runtime_error("ffmpeg failed (MYPLANETENGINE_CINE_VIDEO).");
    }

private:
    void Write() {
        for (;;) {
            std::unique_lock<std::mutex> lock(mMutex);
            mCv.wait(lock, [&] { return mQueued > 0 || mDone; });
            if (mQueued == 0) return;
            const std::vector<BYTE>& b = mBuffers[mHead];
            lock.unlock();
            const bool ok = fwrite(b.data(), 1, b.size(), mPipe) == b.size();
            lock.lock();
            if (!ok) { mFailed = true; mCv.notify_all(); return; }
            mHead ^= 1; --mQueued;
            mCv.notify_all();
        }
    }

    UINT mWidth, mHeight;
    FILE* mPipe = nullptr;
    std::vector<BYTE> mBuffers[2];
    UINT mHead = 0, mQueued = 0;
    bool mDone = false, mFailed = false;
    std::mutex mMutex;
    std::condition_variable mCv;
    std::thread mThread;
};

// Offline 48 kHz 16-bit stereo WAV writer locked 1:1 with fixed-step gameplay video captures (MYPLANETENGINE_FLIGHT_AUDIO).
class FlightAudio {
public:
    explicit FlightAudio(const std::wstring& path, UINT rate = 48000) : mRate(rate) {
        if (_wfopen_s(&mFile, path.c_str(), L"wb") || !mFile)
            throw std::runtime_error("Cannot open MYPLANETENGINE_FLIGHT_AUDIO output WAV.");
        const BYTE header[44] = {};
        fwrite(header, 1, sizeof(header), mFile);
    }
    ~FlightAudio() { Close(); }
    FlightAudio(const FlightAudio&) = delete;
    FlightAudio& operator=(const FlightAudio&) = delete;

    void Write(const float* stereo, UINT frames) {
        if (!mFile || !frames) return;
        mPcm.resize(size_t(frames) * 2);
        for (size_t i = 0; i < mPcm.size(); ++i) {
            const float v = stereo[i] < -1.0f ? -1.0f : (stereo[i] > 1.0f ? 1.0f : stereo[i]);
            mPcm[i] = static_cast<int16_t>(v * 32767.0f);
        }
        fwrite(mPcm.data(), sizeof(int16_t), mPcm.size(), mFile);
        mBytes += static_cast<uint32_t>(mPcm.size() * sizeof(int16_t));
    }

    void Close() {
        if (!mFile) return;
        fseek(mFile, 0, SEEK_SET);
        const uint32_t riffSize = 36u + mBytes, fmtSize = 16u, byteRate = mRate * 4u;
        const uint16_t pcmTag = 1u, channels = 2u, blockAlign = 4u, bits = 16u;
        fwrite("RIFF", 1, 4, mFile); fwrite(&riffSize, 4, 1, mFile);
        fwrite("WAVEfmt ", 1, 8, mFile); fwrite(&fmtSize, 4, 1, mFile);
        fwrite(&pcmTag, 2, 1, mFile); fwrite(&channels, 2, 1, mFile);
        fwrite(&mRate, 4, 1, mFile); fwrite(&byteRate, 4, 1, mFile);
        fwrite(&blockAlign, 2, 1, mFile); fwrite(&bits, 2, 1, mFile);
        fwrite("data", 1, 4, mFile); fwrite(&mBytes, 4, 1, mFile);
        fclose(mFile);
        mFile = nullptr;
    }

private:
    FILE* mFile = nullptr;
    uint32_t mRate = 48000, mBytes = 0;
    std::vector<int16_t> mPcm;
};
