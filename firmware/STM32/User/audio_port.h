/* 47-sample independently decodable IMA blocks, 4/6kHz -> 12kHz.
 * Audio is enabled only by explicit user operation or scheduled alert.
 * PA8 high-Z between audio sessions; external current protection required.
 */
#define AUDIO_SLOTS 128U
#define AUDIO_CAP ((AUDIO_SLOTS-1U)*47U+1U)
typedef struct {
    uint8_t data[AUDIO_SLOTS][27];
    volatile uint8_t wr,rd;
    uint8_t repeat,phase,started,ending,pos,idx;
    int16_t pred;
    int8_t held;
} AudioFifo;
static AudioFifo audio_ch[2];
static uint8_t audio_last_seq[2],audio_seq_valid[2];
static uint16_t audio_last_crc[2];
static volatile uint32_t audio_packets[2],audio_rejected,audio_underruns,audio_mixed_samples,audio_output_samples;
static volatile uint32_t audio_audible_samples;
static volatile uint8_t audio_mute=1,audio_music_gain=25,audio_voice_gain=25;
static uint8_t audio_mode,audio_track,audio_volume=25,audio_request,audio_request_kind;
static uint8_t audio_news=1,audio_forecast=1,audio_order,audio_quiet=1,audio_focus_music;
static uint8_t audio_alarm_tone,audio_focus_tone,audio_alert_volume=25,audio_menu_sel;
static const uint16_t ima_step[89]={7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,24623,27086,29794,32767};
static const int8_t ima_adj[8]={-1,-1,-1,-1,2,4,6,8};
static int audio_clamp(int x,int lo,int hi){return x<lo?lo:x>hi?hi:x;}
static uint8_t audio_next(uint8_t i){return i+1==AUDIO_SLOTS?0:i+1;}
static uint16_t audio_count(AudioFifo*q){
    unsigned w=q->wr,d=q->rd;
    return (w>=d?w-d:w+AUDIO_SLOTS-d)*47U;
}
static void audio_clear(AudioFifo*q){
    q->wr=q->rd=0;q->phase=q->started=q->ending=q->pos=q->idx=0;q->held=0;q->pred=0;
}
/* Fast CRC/queue acknowledgement, no ADPCM decode in SPI ISR. */
static int audio_receive(const uint8_t*p){
    unsigned ch=p[2]-3,seq=p[3]>>3;
    uint16_t crc=p[30]|((uint16_t)p[31]<<8);
    AudioFifo*q=&audio_ch[ch];
    uint8_t w,next;
    if(audio_seq_valid[ch]&&audio_last_seq[ch]==seq&&audio_last_crc[ch]==crc)return 1;
    if(p[6]>88){audio_rejected++;return 0;}
    if(p[3]&2)audio_clear(q);
    w=q->wr;next=audio_next(w);
    if(next==q->rd)return 0;
    memcpy(q->data[w],p+3,27);
    q->wr=next;
    if(p[3]&4)q->ending=1;
    audio_last_seq[ch]=seq;audio_last_crc[ch]=crc;audio_seq_valid[ch]=1;
    audio_packets[ch]++;return 1;
}
/* Atomic all-or-none batch reservation, independently checked ADPCM blocks. */
static int audio_batch_receive(const uint8_t*p,uint16_t crc){
    unsigned ch=p[2]-6,seq=p[3]>>3,n=p[4],i;
    AudioFifo*q=&audio_ch[ch];
    uint8_t w;
    if(audio_seq_valid[ch]&&audio_last_seq[ch]==seq&&audio_last_crc[ch]==crc)return 1;
    if(n<1||n>4){audio_rejected++;return 0;}
    for(i=0;i<n;i++)if(p[5+i*26+2]>88){audio_rejected++;return 0;}
    if(p[3]&2)audio_clear(q);
    if(audio_count(q)+n*47>AUDIO_CAP-1)return 0;
    w=q->wr;
    for(i=0;i<n;i++){
        q->data[w][0]=(p[3]&1)|((i==0)?(p[3]&2):0)|((i+1==n)?(p[3]&4):0);
        memcpy(q->data[w]+1,p+5+i*26,26);
        w=audio_next(w);
    }
    q->wr=w;
    if(p[3]&4)q->ending=1;
    audio_last_seq[ch]=seq;audio_last_crc[ch]=crc;audio_seq_valid[ch]=1;
    audio_packets[ch]+=n;return 1;
}
static void audio_control(const uint8_t*p){
    if(p[4]&1){audio_clear(&audio_ch[0]);audio_seq_valid[0]=0;}
    if(p[4]&2){audio_clear(&audio_ch[1]);audio_seq_valid[1]=0;}
    if(p[4]&4)audio_ch[0].ending=1;
    if(p[4]&8)audio_ch[1].ending=1;
    /* Gain authority: local persisted keypad settings. */
    
}
static int audio_sample(AudioFifo*q){
    unsigned code,step,d;
    const uint8_t*p;
    if(!q->started){
        if(audio_count(q)>=1880||(q->ending&&audio_count(q)))q->started=1;
        else return 0;
    }
    if(q->phase){q->phase--;return q->held;}
    if(q->pos==47){q->rd=audio_next(q->rd);q->pos=0;}
    if(q->rd==q->wr){
        if(!q->ending)audio_underruns++;
        q->started=q->ending=0;q->held=0;return 0;
    }
    p=q->data[q->rd];
    if(q->pos==0){
        q->repeat=(p[0]&1)?2:3;
        q->pred=(int16_t)(p[1]|((uint16_t)p[2]<<8));q->idx=p[3];
    }else{
        unsigned j=q->pos-1;
        code=(p[4+j/2]>>((j&1)*4))&15;step=ima_step[q->idx];
        d=step>>3;if(code&4)d+=step;if(code&2)d+=step>>1;if(code&1)d+=step>>2;
        q->pred=audio_clamp(q->pred+(code&8?-(int)d:(int)d),-32768,32767);
        q->idx=audio_clamp(q->idx+ima_adj[code&7],0,88);
    }
    q->held=q->pred>>8;q->pos++;q->phase=q->repeat-1;return q->held;
}
static void audio_output(void){
    int m=audio_sample(&audio_ch[0]),v=audio_sample(&audio_ch[1]),mix;
    int active=audio_ch[0].started||audio_ch[1].started;
    if(audio_ch[0].started&&audio_ch[1].started)audio_mixed_samples++;
    if(audio_mute||!active){
        if(playing){pinmode(GPIOA,8,4);playing=0;}
        TIM1->CCR1=128;return;
    }
    /* Digital attenuation for low-volume protected-speaker bring-up. */
    mix=m*audio_music_gain/(audio_ch[1].started?400:100)+v*audio_voice_gain/100;
    /* Bounded soft compression: low-level gain 2x, unchanged peak duty range. */
    TIM1->CCR1=128+(mix<0?-1:1)*(84*(mix<0?-mix:mix)/(42+(mix<0?-mix:mix)));
    if(!playing){pinmode(GPIOA,8,0xb);playing=1;}
    audio_output_samples++;
    if(mix)audio_audible_samples++;
}
