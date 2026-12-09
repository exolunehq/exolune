#include "FlightComputer.h"
#include <objbase.h>
#include <shlobj.h>
#include <winsqlite/winsqlite3.h>
#include <cstring>
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "winsqlite3.lib")
#pragma comment(lib, "shell32.lib")

namespace FlightComputer {
namespace {
constexpr DWORD Capacity = 32768;
std::wstring DataDirectory() {
    wchar_t overridePath[32768];
    const DWORD count = GetEnvironmentVariableW(L"EXOLUNE_COMPUTER_DATA", overridePath, _countof(overridePath));
    if (count && count < _countof(overridePath)) return overridePath;
    PWSTR local = nullptr;
    if (FAILED(SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &local))) return {};
    std::wstring dir = std::wstring(local) + L"\\Exolune\\computer";
    CoTaskMemFree(local);
    return dir;
}
}

std::string Utf8(const std::wstring& value) {
    const int size = WideCharToMultiByte(CP_UTF8, 0, value.data(), int(value.size()), nullptr, 0, nullptr, nullptr);
    std::string out(size, '\0');
    if (size) WideCharToMultiByte(CP_UTF8, 0, value.data(), int(value.size()), &out[0], size, nullptr, nullptr);
    return out;
}
std::wstring Wide(const std::string& value) {
    const int size = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.data(), int(value.size()), nullptr, 0);
    std::wstring out(size, L'\0');
    if (size) MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.data(), int(value.size()), &out[0], size);
    return out;
}
Link::~Link() { Close(); }
void Link::Close() {
    if (job) CloseHandle(job); // the bootstrap, installer and worker belong to this game
    if (process) CloseHandle(process);
    if (reply) UnmapViewOfFile(reply);
    if (mapping) CloseHandle(mapping);
    process = job = mapping = nullptr;
    reply = nullptr;
    ticket.clear();
}
bool Link::Running() const { return process && WaitForSingleObject(process, 0) == WAIT_TIMEOUT; }
bool Link::Start(HWND game, const std::wstring& bootstrap) {
    if (Running()) return true;
    Close();
    GUID id;
    wchar_t guid[40];
    if (bootstrap.empty() || FAILED(CoCreateGuid(&id)) || !StringFromGUID2(id, guid, _countof(guid))) return false;
    ticket = Utf8(guid);
    const auto name = std::wstring(L"Local\\ExoluneComputer") + guid;
    mapping = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, Capacity, name.c_str());
    if (!mapping) return false;
    reply = static_cast<char*>(MapViewOfFile(mapping, FILE_MAP_WRITE, 0, 0, Capacity));
    job = CreateJobObjectW(nullptr, nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits = {};
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!reply || !job || !SetInformationJobObject(job, JobObjectExtendedLimitInformation, &limits, sizeof(limits))) return false;
    wchar_t python[MAX_PATH];
    if (!SearchPathW(nullptr, L"py.exe", nullptr, MAX_PATH, python, nullptr)) return false;
    std::wstring args = L"\"" + std::wstring(python) + L"\" -3 -E \"" + bootstrap + L"\" " +
                        std::to_wstring(reinterpret_cast<UINT_PTR>(game)) + L" " + guid;
    STARTUPINFOW start = {sizeof(start)};
    PROCESS_INFORMATION child = {};
    if (!CreateProcessW(python, &args[0], nullptr, nullptr, FALSE, CREATE_NO_WINDOW | CREATE_SUSPENDED,
                        nullptr, nullptr, &start, &child)) return false;
    const bool ready = AssignProcessToJobObject(job, child.hProcess) && ResumeThread(child.hThread) != DWORD(-1);
    if (!ready) TerminateProcess(child.hProcess, 1);
    CloseHandle(child.hThread);
    process = child.hProcess;
    return ready;
}
bool Link::Request(const COPYDATASTRUCT& packet, std::string& command) const {
    if (!reply || !Running() || packet.dwData != Protocol || !packet.lpData ||
        packet.cbData <= ticket.size() + 1 || packet.cbData >= Capacity) return false;
    const auto* data = static_cast<const char*>(packet.lpData);
    if (memcmp(data, ticket.data(), ticket.size()) || data[ticket.size()] != '\t') return false;
    command.assign(data + ticket.size() + 1, packet.cbData - ticket.size() - 1);
    return true;
}
LRESULT Link::Reply(const std::string& line) const {
    if (line.empty() || line.size() >= Capacity) return 0;
    memcpy(reply, line.data(), line.size());
    return static_cast<LRESULT>(line.size());
}

bool ChartExists(const std::string& chart) {
    const auto dir = DataDirectory();
    if (dir.empty()) return false;
    sqlite3* db = nullptr;
    sqlite3_stmt* row = nullptr;
    const auto path = Utf8(dir + L"\\navigation.sqlite3");
    const bool found = sqlite3_open_v2(path.c_str(), &db, SQLITE_OPEN_READONLY, nullptr) == SQLITE_OK &&
        sqlite3_prepare_v2(db, "SELECT 1 FROM terrain_sites WHERE chart=? LIMIT 1", -1, &row, nullptr) == SQLITE_OK &&
        sqlite3_bind_text(row, 1, chart.c_str(), -1, SQLITE_STATIC) == SQLITE_OK && sqlite3_step(row) == SQLITE_ROW;
    sqlite3_finalize(row);
    sqlite3_close(db);
    return found;
}

bool StoreChart(const std::string& chart, const std::vector<ChartSite>& sites) {
    const auto dir = DataDirectory();
    if (dir.empty() || sites.empty()) return false;
    SHCreateDirectoryExW(nullptr, dir.c_str(), nullptr);
    sqlite3* db = nullptr;
    sqlite3_stmt* insert = nullptr;
    bool ok = sqlite3_open16((dir + L"\\navigation.sqlite3").c_str(), &db) == SQLITE_OK &&
        sqlite3_busy_timeout(db, 2000) == SQLITE_OK &&
        sqlite3_exec(db, "BEGIN IMMEDIATE; CREATE TABLE IF NOT EXISTS terrain_sites("
            "chart TEXT, id TEXT, kind TEXT, lat REAL, lon REAL, ground_m REAL, sea_temperature_c REAL, "
            "rain_mm REAL, relief_m REAL, slope REAL, PRIMARY KEY(chart,id)) WITHOUT ROWID", nullptr, nullptr, nullptr) == SQLITE_OK &&
        sqlite3_prepare_v2(db, "INSERT OR IGNORE INTO terrain_sites VALUES(?,?,?,?,?,?,?,?,?,?)", -1, &insert, nullptr) == SQLITE_OK;
    for (const auto& site : sites) {
        if (!ok) break;
        sqlite3_bind_text(insert, 1, chart.c_str(), -1, SQLITE_STATIC);
        sqlite3_bind_text(insert, 2, site.id.c_str(), -1, SQLITE_STATIC);
        sqlite3_bind_text(insert, 3, site.kind.c_str(), -1, SQLITE_STATIC);
        int i = 4;
        for (double value : {site.latitude, site.longitude, site.ground, site.seaTemperature, site.annualRain, site.relief, site.slope})
            sqlite3_bind_double(insert, i++, value);
        ok = sqlite3_step(insert) == SQLITE_DONE;
        sqlite3_reset(insert);
    }
    sqlite3_finalize(insert);
    // Closing on failure rolls back the complete survey. Personal visits use separate tables.
    if (ok) ok = sqlite3_exec(db, "COMMIT", nullptr, nullptr, nullptr) == SQLITE_OK;
    sqlite3_close(db);
    return ok;
}

// The journal exists even if the player never opens the console or supplies cloud credentials.
bool RecordTouchdown(const Touchdown& landing, int busyTimeoutMs) {
    const auto dir = DataDirectory();
    if (dir.empty()) return false;
    SHCreateDirectoryExW(nullptr, dir.c_str(), nullptr);
    sqlite3* db = nullptr;
    sqlite3_stmt* insert = nullptr;
    bool ok = sqlite3_open16((dir + L"\\navigation.sqlite3").c_str(), &db) == SQLITE_OK &&
        sqlite3_busy_timeout(db, busyTimeoutMs) == SQLITE_OK &&
        sqlite3_exec(db, "CREATE TABLE IF NOT EXISTS landings(id INTEGER PRIMARY KEY,seed INTEGER NOT NULL,"
                     "body INTEGER NOT NULL,lat REAL NOT NULL,lon REAL NOT NULL,ground REAL NOT NULL,"
                     "altitude REAL NOT NULL,utc INTEGER NOT NULL)", nullptr, nullptr, nullptr) == SQLITE_OK &&
        sqlite3_prepare_v2(db, "INSERT INTO landings(seed,body,lat,lon,ground,altitude,utc)"
                           " VALUES(?,?,?,?,?,?,?)", -1, &insert, nullptr) == SQLITE_OK;
    if (ok) {
        sqlite3_bind_int64(insert, 1, landing.seed);
        sqlite3_bind_int(insert, 2, landing.site.body);
        sqlite3_bind_double(insert, 3, landing.site.latitude);
        sqlite3_bind_double(insert, 4, landing.site.longitude);
        sqlite3_bind_double(insert, 5, landing.site.ground);
        sqlite3_bind_double(insert, 6, landing.altitude);
        sqlite3_bind_int64(insert, 7, landing.utc);
        ok = sqlite3_step(insert) == SQLITE_DONE;
    }
    sqlite3_finalize(insert);
    if (db) sqlite3_close(db);
    return ok;
}
}
