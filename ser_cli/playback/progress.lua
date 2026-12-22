local mp = require 'mp'
local last, duration = 0, 0
local function signal(name)
    io.stdout:write(name, '\n')
    io.stdout:flush()
end
local function window(_, ready)
    if ready then
        mp.unobserve_property(window)
        signal('SER_WINDOW')
    end
end
mp.observe_property('vo-configured', 'bool', window)
local function cache()
    local t = mp.get_property_number('demuxer-cache-duration')
    if t and t >= 0 and t < math.huge then
        signal('SER_BUFFER_MS=' .. math.floor(t * 1000))
    end
end
local sampler = mp.add_periodic_timer(0.25, cache)
local function frame()
    local video = mp.get_property_native('video-params')
    if video or (not mp.get_property_native('vid') and mp.get_property_native('audio-params')) then
        mp.unregister_event(frame)
        sampler:kill()
        cache()
        if os.getenv('SER_LIVE') == '1' then
            mp.add_periodic_timer(0.5, function()
                local buffer = mp.get_property_number('demuxer-cache-duration', -1)
                signal(string.format('SER_LIVE=%d %d %d %d',
                    math.floor(last * 1000), math.floor(duration * 1000),
                    mp.get_property_bool('pause') and 1 or 0, math.floor(buffer * 1000)))
            end)
        end
        signal(video and 'SER_FRAME' or 'SER_AUDIO')
    end
end
mp.register_event('playback-restart', frame)

mp.observe_property('duration', 'number', function(_, t)
    if t and t > 0 and t < math.huge then duration = t end
end)
mp.observe_property('time-pos', 'number', function(_, t)
    if t then last = math.max(0, t) end
end)
mp.register_event('end-file', function(event)
    local f = assert(io.open(os.getenv('SER_RESULT'), 'w'))
    f:write(math.floor(last * 1000), ' ', event.reason or 'error', ' ', math.floor(duration * 1000))
    f:close()
end)
