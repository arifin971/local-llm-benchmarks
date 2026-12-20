@echo off
call "C:\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=<R8>\work\r8\tools\pydeps\cmake\data\bin;<R8>\work\r8\tools\pydeps\bin;C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin;%PATH%"
cmake --build "<R8>\work\r8_shortlist\build" --target basalt -j 8 > "<R8>\work\r8_shortlist\logs\build_profile.log" 2>&1
if errorlevel 1 exit /b 3
echo BUILD_PROFILE_OK
