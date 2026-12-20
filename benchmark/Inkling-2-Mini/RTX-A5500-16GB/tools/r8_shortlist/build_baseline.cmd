@echo off
call "C:\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if errorlevel 1 exit /b 1
set "PATH=<R8>\work\r8\tools\pydeps\cmake\data\bin;<R8>\work\r8\tools\pydeps\bin;C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.2\bin;%PATH%"
cmake -S "<R8>\work\r8_shortlist\repo" -B "<R8>\work\r8_shortlist\build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DBASALT_MODELS=inkling2 -DCMAKE_CUDA_ARCHITECTURES=86 -DBASALT_NVTX=OFF -DBUILD_TESTING=ON > "<R8>\work\r8_shortlist\logs\configure.log" 2>&1
if errorlevel 1 exit /b 2
cmake --build "<R8>\work\r8_shortlist\build" --target basalt inkling2_dflash2_parity inkling2_draft_vocab_test -j 16 > "<R8>\work\r8_shortlist\logs\build_baseline.log" 2>&1
if errorlevel 1 exit /b 3
echo BUILD_BASELINE_OK
exit /b 0
