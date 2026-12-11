/* SkyDesk STM32F103C8 display, input and audio controller. */
#include "stm32f10x.h"
#include "ui_assets.h"
#include <stdint.h>
#include <string.h>
#include <stdio.h>

typedef struct {GPIO_TypeDef *g; uint16_t scl,sda;} Bus;
static const Bus i1={GPIOB,1U<<6,1U<<7}, i2={GPIOB,1U<<10,1U<<11};
static volatile uint8_t scan1[16],scan2[16];
static volatile uint32_t ms,rx_ok,rx_bad,rx_overrun;
static volatile uint8_t mb[32], mb_ready;
static uint8_t frame[32],rxbuf[111],rxn,rx_target=32;
static volatile uint8_t tx_status[48],tx_snapshot[48],tx_pos=255,tx_len=48;
static volatile uint8_t network_mb[32],network_ready;
static uint32_t last_spi_byte;
static uint8_t have_frame,rtc_synced;
static uint32_t last_rx,last_rtc;
static volatile uint8_t playing;
static uint8_t screen[1024],oled_ok,pcf_ok,keys_ok,mpu_ok,rtc_ok,light_ok;
static uint8_t muted=1,rtc_time[7];
static uint16_t lux;
static char key_shown='-';
static uint8_t page,clock_face,menu_sel,role=3,phase,scene_pause,focus_run,focus_done,alarm_on,alarm_hour=7,alarm_minute;
static uint32_t focus_seconds=1500,focus_tick;
static uint16_t focus_remainder_ms;
static unsigned weekday_now(void);
static uint8_t focus_minutes=25;
static uint8_t alarm_active,snooze_armed,alarm_repeat,alarm_edit,alarm_digits,alarm_snoozes;
static uint32_t alarm_input,snooze_until,focus_total_minutes,alarm_started;
static uint16_t focus_count,alarm_stamp;
static int8_t hist_temp[60],hist_hum[60];
static uint8_t hist_count,hist_head;
static uint32_t hist_tick;

#define CYCCNT (*(volatile uint32_t*)0xE0001004UL)
#define DWTCTRL (*(volatile uint32_t*)0xE0001000UL)
#define DEMCR (*(volatile uint32_t*)0xE000EDFCUL)
static uint32_t cycles_us;
static void delay_us(uint32_t us){
    uint32_t s=CYCCNT,n=us*cycles_us;
    while((uint32_t)(CYCCNT-s)<n){}
}
static void delay_ms(uint32_t n){while(n--)delay_us(1000);}
static void pinmode(GPIO_TypeDef *p,uint8_t n,uint8_t mode){
    volatile uint32_t *r=(n<8)?&p->CRL:&p->CRH;
    uint32_t shift=(n&7)*4;
    *r=(*r&~(15UL<<shift))|((uint32_t)mode<<shift);
}
static void high(GPIO_TypeDef*p,uint16_t pin){p->BSRR=pin;}
static void low(GPIO_TypeDef*p,uint16_t pin){p->BRR=pin;}
static int scl_hi(const Bus*b){
    unsigned k;
    high(b->g,b->scl);
    for(k=0;k<100;k++){if(b->g->IDR&b->scl)return 1;delay_us(1);}
    return 0;
}
static int istart(const Bus*b){
    high(b->g,b->sda);if(!scl_hi(b))return 0;delay_us(4);
    if(!(b->g->IDR&b->sda))return 0;
    low(b->g,b->sda);delay_us(4);low(b->g,b->scl);return 1;
}
static void istop(const Bus*b){
    low(b->g,b->sda);delay_us(3);scl_hi(b);delay_us(4);
    high(b->g,b->sda);delay_us(4);
}
static int ibyte(const Bus*b,uint8_t v){
    int k,ack;
    for(k=0;k<8;k++){
        if(v&0x80)high(b->g,b->sda);else low(b->g,b->sda);
        delay_us(3);if(!scl_hi(b))return 0;
        delay_us(4);low(b->g,b->scl);v<<=1;
    }
    high(b->g,b->sda);delay_us(3);if(!scl_hi(b))return 0;
    delay_us(3);ack=!(b->g->IDR&b->sda);low(b->g,b->scl);return ack;
}
static int ireadbyte(const Bus*b,uint8_t *v,int ack){
    int k;*v=0;high(b->g,b->sda);
    for(k=0;k<8;k++){
        delay_us(3);if(!scl_hi(b))return 0;delay_us(3);
        *v=(uint8_t)((*v<<1)|((b->g->IDR&b->sda)?1:0));
        low(b->g,b->scl);
    }
    if(ack)low(b->g,b->sda);else high(b->g,b->sda);
    delay_us(3);if(!scl_hi(b))return 0;delay_us(3);
    low(b->g,b->scl);high(b->g,b->sda);return 1;
}
static int iw(const Bus*b,uint8_t addr,const uint8_t*d,unsigned n){
    unsigned k;int ok=istart(b);
    if(ok)ok=ibyte(b,addr<<1);
    for(k=0;k<n&&ok;k++)ok=ibyte(b,d[k]);
    istop(b);return ok;
}
static int ir(const Bus*b,uint8_t addr,uint8_t*d,unsigned n){
    unsigned k;int ok=istart(b);
    if(ok)ok=ibyte(b,(addr<<1)|1);
    for(k=0;k<n&&ok;k++)ok=ireadbyte(b,d+k,k+1<n);
    istop(b);return ok;
}
static int regread(const Bus*b,uint8_t a,uint8_t reg,uint8_t*d,unsigned n){
    unsigned k;int ok=istart(b);
    if(ok)ok=ibyte(b,a<<1);
    if(ok)ok=ibyte(b,reg);
    if(ok)ok=istart(b);
    if(ok)ok=ibyte(b,(a<<1)|1);
    for(k=0;k<n&&ok;k++)ok=ireadbyte(b,d+k,k+1<n);
    istop(b);return ok;
}
static int regwrite(const Bus*b,uint8_t a,uint8_t reg,uint8_t v){
    uint8_t d[2]={reg,v};return iw(b,a,d,2);
}
static int cmd(uint8_t v){uint8_t d[2]={0,v};return iw(&i1,0x3c,d,2);}
static int oled_init(void){
    static const uint8_t init[]={0xAE,0x20,0x02,0xB0,0xC8,0x00,0x10,0x40,0x81,0x5F,0xA1,0xA6,0xA8,0x3F,0xA4,0xD3,0x00,0xD5,0x80,0xD9,0xF1,0xDA,0x12,0xDB,0x40,0x8D,0x14,0xAF};
    unsigned k;for(k=0;k<sizeof(init);k++)if(!cmd(init[k]))return 0;return 1;
}
static uint8_t oled_shadow[1024],oled_shadow_valid;
/* One page/column command stream (5 wire bytes) and one data stream
 * (2 prefix bytes). Splitting a clean gap longer than seven costs less
 * wire traffic; a tie stays joined to avoid extra START/STOPs. */
static int oled_flush(void){
    unsigned p,i,j,end,last,base;uint8_t addr[4];int ok;
    for(p=0;p<8;p++){
        base=p*128;i=0;
        while(i<128){
            if(oled_shadow_valid){
                while(i<128&&screen[base+i]==oled_shadow[base+i])i++;
                if(i==128)break;
                last=i;
                for(j=i+1;j<128&&j-last<=8;j++)
                    if(screen[base+j]!=oled_shadow[base+j])last=j;
                end=last+1;
            }else end=128;
            addr[0]=0;addr[1]=(uint8_t)(0xb0+p);addr[2]=(uint8_t)(i&15);addr[3]=(uint8_t)(0x10|(i>>4));
            if(!iw(&i1,0x3c,addr,4)){oled_shadow_valid=0;return 0;}
            ok=istart(&i1);
            if(ok)ok=ibyte(&i1,0x78);
            if(ok)ok=ibyte(&i1,0x40);
            for(j=i;j<end&&ok;j++)ok=ibyte(&i1,screen[base+j]);
            istop(&i1);
            if(!ok){oled_shadow_valid=0;return 0;}
            memcpy(oled_shadow+base+i,screen+base+i,end-i);
            i=end;
        }
    }
    oled_shadow_valid=1;return 1;
}
static const uint8_t digits[10][5]={
{0x3e,0x51,0x49,0x45,0x3e},{0,0x42,0x7f,0x40,0},{0x42,0x61,0x51,0x49,0x46},{0x24,0x41,0x45,0x4b,0x31},{0x18,0x14,0x12,0x7f,0x10},{0x27,0x45,0x45,0x45,0x39},{0x3c,0x4a,0x49,0x49,0x30},{1,0x71,9,5,3},{0x36,0x49,0x49,0x49,0x36},{6,0x49,0x49,0x29,0x1e}};
static const uint8_t letters[26][5]={
{0x7e,0x11,0x11,0x11,0x7e},{0x7f,0x49,0x49,0x49,0x36},{0x3e,0x41,0x41,0x41,0x22},{0x7f,0x41,0x41,0x22,0x1c},{0x7f,0x49,0x49,0x49,0x41},{0x7f,9,9,9,1},{0x3e,0x41,0x49,0x49,0x7a},{0x7f,8,8,8,0x7f},{0,0x41,0x7f,0x41,0},{0x20,0x40,0x41,0x3f,1},{0x7f,8,0x14,0x22,0x41},{0x7f,0x40,0x40,0x40,0x40},{0x7f,2,0x0c,2,0x7f},{0x7f,4,8,0x10,0x7f},{0x3e,0x41,0x41,0x41,0x3e},{0x7f,9,9,9,6},{0x3e,0x41,0x51,0x24,0x5e},{0x7f,9,0x19,0x29,0x46},{0x46,0x49,0x49,0x49,0x31},{1,1,0x7f,1,1},{0x3f,0x40,0x40,0x40,0x3f},{0x1f,0x20,0x40,0x20,0x1f},{0x3f,0x40,0x38,0x40,0x3f},{0x63,0x14,8,0x14,0x63},{7,8,0x70,8,7},{0x61,0x51,0x49,0x45,0x43}};
static void line(unsigned row,const char*s){
    unsigned x=0,k;const uint8_t*f;uint8_t sym[5];
    while(*s&&x+5<128){
        char c=*s++;
        if(c>='0'&&c<='9')f=digits[c-'0'];
        else if(c>='A'&&c<='Z')f=letters[c-'A'];
        else{
            memset(sym,0,5);
            if(c=='-')sym[1]=sym[2]=sym[3]=8;
            if(c==':')sym[2]=0x24;
            if(c=='.')sym[2]=0x60;
            if(c=='/') {sym[0]=0x20;sym[1]=0x10;sym[2]=8;sym[3]=4;sym[4]=2;}
            if(c=='%'){sym[0]=0x63;sym[1]=0x13;sym[2]=8;sym[3]=0x64;sym[4]=0x63;}
            if(c=='#'){sym[0]=0x14;sym[1]=0x7f;sym[2]=0x14;sym[3]=0x7f;sym[4]=0x14;}
            if(c=='*'){sym[0]=0x14;sym[1]=8;sym[2]=0x3e;sym[3]=8;sym[4]=0x14;}
            if(c=='?'){sym[0]=2;sym[1]=1;sym[2]=0x51;sym[3]=9;sym[4]=6;}
            f=sym;
        }
        for(k=0;k<5;k++)screen[row*128+x++]=f[k];
        x++;
    }
}
static uint16_t crc16(const uint8_t*p,unsigned n){
    static const uint16_t tab[16]={0,52225,55297,5120,61441,15360,10240,58369,40961,27648,30720,46081,20480,39937,34817,17408};
    uint16_t c=65535;unsigned k;
    for(k=0;k<n;k++){c^=p[k];c=(c>>4)^tab[c&15];c=(c>>4)^tab[c&15];}
    return c;
}
#include "audio_port.h"
void SPI2_IRQHandler(void){
    uint16_t s=SPI2->SR;uint8_t b;unsigned j;
    if(s&SPI_SR_OVR){(void)SPI2->DR;(void)SPI2->SR;rxn=0;tx_pos=255;rx_overrun++;return;}
    if(!(s&SPI_SR_RXNE))return;
    b=(uint8_t)SPI2->DR;
    if((uint32_t)(ms-last_spi_byte)>50){rxn=0;tx_pos=255;}
    last_spi_byte=ms;
    if(tx_pos<tx_len){
        if(SPI2->SR&SPI_SR_TXE)SPI2->DR=tx_snapshot[tx_pos++];
        return;
    }
    if(rxn==0){rx_target=32;if(b==0xa5)rxbuf[rxn++]=b;return;}
    if(rxn==1&&b!=0x5a){rxn=(b==0xa5)?1:0;return;}
    rxbuf[rxn++]=b;
    if(rxn==5&&(rxbuf[2]==6||rxbuf[2]==7)){
        if(rxbuf[4]<1||rxbuf[4]>4){rx_bad++;rxn=0;return;}
        rx_target=7+26*rxbuf[4];
    }
    if(rxn==rx_target){
        unsigned tail=rx_target-2;
        uint16_t c=crc16(rxbuf,tail);
        if(rxbuf[2]>=1&&rxbuf[2]<=7&&rxbuf[tail]==(c&255)&&rxbuf[tail+1]==(c>>8)){
            if(rxbuf[2]<=2){
                if(rxbuf[2]==1){for(j=0;j<32;j++)mb[j]=rxbuf[j];mb_ready=1;}
                else{for(j=0;j<32;j++)network_mb[j]=rxbuf[j];network_ready=1;}
                rx_ok++;
                for(j=0;j<48;j++)tx_snapshot[j]=tx_status[j];
                tx_len=48;
            }else{
                unsigned ch=(rxbuf[2]==4||rxbuf[2]==7)?1:0,ok=1;
                uint16_t free;
                if(rxbuf[2]==5)audio_control(rxbuf);else if(rxbuf[2]>=6)ok=audio_batch_receive(rxbuf,c);else ok=audio_receive(rxbuf);
                free=AUDIO_CAP-1-audio_count(&audio_ch[ch]);
                tx_snapshot[0]=0xAC;tx_snapshot[1]=ok|((rxbuf[3]>>3)<<1);tx_snapshot[2]=free&255;tx_snapshot[3]=free>>8;
                tx_snapshot[4]=0xCA;tx_len=5;
            }
            tx_pos=0;
            if(SPI2->SR&SPI_SR_TXE)SPI2->DR=tx_snapshot[tx_pos++];
        }else rx_bad++;
        rxn=0;
    }
}
void EXTI15_10_IRQHandler(void){
    if(EXTI->PR&(1UL<<12)){
        EXTI->PR=1UL<<12;
        if(GPIOB->IDR&(1U<<12)){rxn=0;tx_pos=255;}
    }
}
void TIM3_IRQHandler(void){if(TIM3->SR&1){TIM3->SR=0;ms++;}}
void TIM2_IRQHandler(void){
    if(TIM2->SR&1){
        TIM2->SR=0;
        audio_output();
    }
}
static void stop_audio(void){audio_mute=1;}
static uint8_t bcd(uint8_t n){return ((n/10)<<4)|(n%10);}
static uint8_t dec(uint8_t n){return (n>>4)*10+(n&15);}
static int valid_bcd(uint8_t n){return (n&15)<10&&(n>>4)<10;}
static int valid_date(uint8_t y,uint8_t m,uint8_t d){
    static const uint8_t days[]={31,28,31,30,31,30,31,31,30,31,30,31};
    if(y>99||m<1||m>12||d<1)return 0;
    return d<=days[m-1]+(m==2&&y%4==0);
}
/* 1..37200 uniquely identifies a date in the supported 2000..2099 interval. */
static uint16_t calendar_stamp(uint8_t y,uint8_t m,uint8_t d){
    return valid_date(y,m,d)?(uint16_t)((unsigned)y*372U+(m-1U)*31U+d):0;
}
static void advance_focus(uint32_t now){
    uint32_t elapsed,whole,part;
    if(!focus_run)return;
    elapsed=now-focus_tick;focus_tick=now;
    whole=elapsed/1000U;part=elapsed%1000U+focus_remainder_ms;
    if(part>=1000U){part-=1000U;whole++;}
    focus_remainder_ms=(uint16_t)part;
    if(whole>=focus_seconds){
        focus_seconds=0;focus_run=0;focus_done=1;focus_remainder_ms=0;
        if(focus_count!=0xffffU)focus_count++;
        if(focus_total_minutes<=0xffffffffU-focus_minutes)focus_total_minutes+=focus_minutes;
        else focus_total_minutes=0xffffffffU;
    }else focus_seconds-=whole;
}
static void toggle_focus(uint32_t now){
    if(focus_run){advance_focus(now);focus_run=0;}
    else {if(focus_done){focus_seconds=focus_minutes*60U;focus_remainder_ms=0;focus_done=0;}
        focus_tick=now;focus_run=1;}
}
static void edit_time_text(char *out,uint32_t input,unsigned count){
    static const uint8_t slots[]={0,1,3,4};
    unsigned i;
    memcpy(out,"--:--",6);
    if(count>4)count=4;
    for(i=count;i>0;i--){out[slots[i-1]]=(char)('0'+input%10);input/=10;}
}
static int set_rtc(void){
    uint8_t a[8],status;
    unsigned y=2000+frame[8],m=frame[9],d=frame[10];
    static const unsigned weekday_offset[]={0,3,2,5,0,3,5,1,4,6,2,4};
    if(!valid_date(frame[8],m,d)||frame[11]>23||frame[12]>59||frame[13]>59)return 0;
    if(m<3)y--;
    a[0]=0;a[1]=bcd(frame[13]);a[2]=bcd(frame[12]);a[3]=bcd(frame[11]);
    a[4]=(uint8_t)((y+y/4-y/100+y/400+weekday_offset[m-1]+d)%7+1);
    a[5]=bcd(d);a[6]=bcd(m);a[7]=bcd(frame[8]);
    if(!iw(&i2,0x68,a,8)||!regread(&i2,0x68,0x0f,&status,1))return 0;
    return regwrite(&i2,0x68,0x0f,status&0x7f);
}
static void read_rtc(void){
    uint8_t a[7],s;
    rtc_ok=0;
    if(!regread(&i2,0x68,0,a,7)||!regread(&i2,0x68,0x0f,&s,1))return;
    if(s&0x80||a[2]&0x40||a[5]&0x80)return;
    if(!valid_bcd(a[0]&0x7f)||!valid_bcd(a[1]&0x7f)||!valid_bcd(a[2]&0x3f)||
       !valid_bcd(a[4]&0x3f)||!valid_bcd(a[5]&0x1f)||!valid_bcd(a[6]))return;
    rtc_time[0]=dec(a[0]&0x7f);rtc_time[1]=dec(a[1]&0x7f);rtc_time[2]=dec(a[2]&0x3f);
    rtc_time[3]=dec(a[4]&0x3f);rtc_time[4]=dec(a[5]&0x1f);rtc_time[5]=dec(a[6]);
    rtc_ok=valid_date(rtc_time[5],rtc_time[4],rtc_time[3])&&rtc_time[0]<60&&rtc_time[1]<60&&rtc_time[2]<24;
}
static char scan_keys(void){
    static const char k[16]="123A456B789C*0#D";
    uint8_t v,x;unsigned r,c,count=0;char out=0;
    keys_ok=1;
    for(r=0;r<4;r++){
        v=0xff^(1U<<r);
        if(!iw(&i1,0x24,&v,1)||!ir(&i1,0x24,&x,1)){keys_ok=0;break;}
        for(c=0;c<4;c++)if(!(x&(1U<<(c+4)))){count++;out=k[4*r+c];}
    }
    v=0xff;if(!iw(&i1,0x24,&v,1))keys_ok=0;
    return keys_ok&&count==1?out:0;
}
static void read_inputs(void){
    uint8_t v=0xff;
    pcf_ok=iw(&i1,0x20,&v,1)&&ir(&i1,0x20,&v,1);
    muted=!pcf_ok||!(v&8);
    if(muted)stop_audio();
}
static void scan_bus(const Bus*b,volatile uint8_t*mask){
    unsigned a,i;
    for(i=0;i<16;i++)mask[i]=0;
    for(a=8;a<120;a++){
        if(iw(b,(uint8_t)a,0,0))mask[a>>3]|=1U<<(a&7);
    }
}
static void read_sensors(void){
    uint8_t b[6],id;
    light_ok=ir(&i1,0x23,b,2);
    if(light_ok)lux=(uint16_t)((((uint32_t)b[0]<<8)|b[1])*5/6);
    mpu_ok=regread(&i1,0x68,0x75,&id,1)&&id==0x68;
    if(mpu_ok){
        regwrite(&i1,0x68,0x6b,0);
        mpu_ok=regread(&i1,0x68,0x3b,b,6);

    }
    read_rtc();
}
static void init_hw(void){
    RCC_ClocksTypeDef clk;uint32_t t1,t2;
    SystemCoreClockUpdate();cycles_us=SystemCoreClock/1000000;
    DEMCR|=1UL<<24;CYCCNT=0;DWTCTRL|=1;
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA|RCC_APB2Periph_GPIOB|RCC_APB2Periph_AFIO|RCC_APB2Periph_TIM1|RCC_APB2Periph_SPI1,ENABLE);
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_SPI2|RCC_APB1Periph_TIM2|RCC_APB1Periph_TIM3|RCC_APB1Periph_TIM4,ENABLE);
    RCC->AHBENR|=RCC_AHBENR_DMA1EN;
    RCC_GetClocksFreq(&clk);t1=clk.PCLK2_Frequency;t2=clk.PCLK1_Frequency;
    if(((RCC->CFGR>>11)&7)>=4)t1*=2;
    if(((RCC->CFGR>>8)&7)>=4)t2*=2;
    high(GPIOB,i1.scl|i1.sda|i2.scl|i2.sda);pinmode(GPIOB,6,6);pinmode(GPIOB,7,6);pinmode(GPIOB,10,6);pinmode(GPIOB,11,6);
    high(GPIOB,1U<<12);pinmode(GPIOB,12,8);pinmode(GPIOB,13,4);pinmode(GPIOB,14,0xb);pinmode(GPIOB,15,4);
    SPI2->CR1=0;SPI2->CR2=SPI_CR2_RXNEIE;SPI2->CR1=SPI_CR1_SPE;
    NVIC_SetPriority(SPI2_IRQn,0);NVIC_EnableIRQ(SPI2_IRQn);
    AFIO->EXTICR[3]=(AFIO->EXTICR[3]&~15UL)|1UL;
    EXTI->IMR|=1UL<<12;EXTI->RTSR|=1UL<<12;EXTI->FTSR&=~(1UL<<12);EXTI->PR=1UL<<12;
    NVIC_SetPriority(EXTI15_10_IRQn,1);NVIC_EnableIRQ(EXTI15_10_IRQn);

    TIM3->PSC=t2/1000000-1;TIM3->ARR=999;TIM3->EGR=1;TIM3->SR=0;TIM3->DIER=1;TIM3->CR1=1;
    NVIC_SetPriority(TIM3_IRQn,3);NVIC_EnableIRQ(TIM3_IRQn);
    pinmode(GPIOA,8,4);TIM1->PSC=0;TIM1->ARR=255;TIM1->CCR1=128;
    TIM1->CCMR1=(6U<<4)|(1U<<3);TIM1->CCER=1;TIM1->BDTR=1U<<15;
    TIM1->EGR=1;TIM1->CR1=(1U<<7)|1U;
    TIM2->PSC=0;TIM2->ARR=t2/12000-1;TIM2->EGR=1;TIM2->SR=0;TIM2->DIER=1;TIM2->CR1=1;
    NVIC_SetPriority(TIM2_IRQn,2);NVIC_EnableIRQ(TIM2_IRQn);
    /* Buzzer PB1 left high-impedance until verified active-low module. */
    pinmode(GPIOB,1,4);
    low(GPIOB,1U<<8);pinmode(GPIOB,8,0xb);
    high(GPIOA,1U<<4);pinmode(GPIOA,4,3);pinmode(GPIOA,5,0xb);pinmode(GPIOA,6,4);pinmode(GPIOA,7,0xb);
    SPI1->CR1=SPI_CR1_MSTR|SPI_CR1_SSM|SPI_CR1_SSI|SPI_CR1_BR|SPI_CR1_SPE;
    (void)t1;
}

static void pixel(int x,int y,int c){
    uint8_t *p,m;
    if(x<0||x>=128||y<0||y>=64)return;
    p=&screen[(y>>3)*128+x];m=1U<<(y&7);
    if(c)*p|=m;else *p&=(uint8_t)~m;
}
#include "scene_port.h"
#include "product_port.h"
static void block(int x,int y,int w,int h){
    int a,b;for(b=y;b<y+h;b++)for(a=x;a<x+w;a++)pixel(a,b,1);
}
static void glyph(const uint8_t*d,unsigned w,unsigned x,unsigned row){
    unsigned i,p;
    if(x+w>128||row>6)return;
    for(p=0;p<2;p++)for(i=0;i<w;i++)screen[(row+p)*128+x+i]|=d[p*w+i];
}
static void zh(const uint8_t*d,unsigned w,unsigned x,unsigned row){
    unsigned i;for(i=0;i<w/16;i++)glyph(d+i*32,16,x+i*16,row);
}
static void ascii16(const char*s,unsigned x,unsigned row){
    unsigned c;while(*s&&x+8<=128){
        c=(unsigned char)*s++;if(c<32||c>126)c=63;
        glyph(ui_ascii+(c-32)*16,8,x,row);x+=8;
    }
}
static void large_clock(const char*s){
    static const uint8_t mask[]={0x3f,0x06,0x5b,0x4f,0x66,0x6d,0x7d,0x07,0x7f,0x6f};
    static const uint8_t seg[7][4]={{3,0,12,3},{15,3,3,10},{15,16,3,10},{3,26,12,3},{0,16,3,10},{0,3,3,10},{3,13,12,3}};
    unsigned k,x=17,m;
    while(*s){
        char c=*s++;
        if(c==':'){block(x+2,25,3,3);block(x+2,34,3,3);x+=9;continue;}
        m=(c>='0'&&c<='9')?mask[c-'0']:0x40;
        for(k=0;k<7;k++)if(m&(1U<<k))block(x+seg[k][0],17+seg[k][1],seg[k][2],seg[k][3]);
        x+=21;
    }
}
/* Layout port of original ui_v2.py; pixel geometry follows the original. */
static const uint8_t *const weather_labels[]={UI_W0,UI_W1,UI_W2,UI_W3,UI_W4,UI_W5,UI_W6,UI_W7,UI_W8,UI_W9,UI_W10,UI_W11,UI_W12,UI_W13,UI_W14,UI_W15,UI_W16,UI_W17,UI_W18};
static const uint8_t weather_widths[]={W_W0,W_W1,W_W2,W_W3,W_W4,W_W5,W_W6,W_W7,W_W8,W_W9,W_W10,W_W11,W_W12,W_W13,W_W14,W_W15,W_W16,W_W17,W_W18};
static const uint8_t weather_icons[]={0,1,2,3,3,3,3,5,4,4,4,4,5,4,6,6,6,6,7};
static const uint8_t *const week_label[]={UI_SUN,UI_MON,UI_TUE,UI_WED,UI_THU,UI_FRI,UI_SAT};
static const uint8_t *const repeat_label[]={UI_DAILY,UI_WORKDAY,UI_WEEKEND,UI_ONCE};
static const uint8_t repeat_width[]={W_DAILY,W_WORKDAY,W_WEEKEND,W_ONCE};
static const uint8_t *const cities_label[]={CITY_0,CITY_1,CITY_2,CITY_3,CITY_4,CITY_5,CITY_6};
static const uint8_t *const menu_label[]={UI_HOME,UI_REAL,UI_FORECAST,UI_ROOM,UI_FOCUS,UI_ALARM,UI_HISTORY,UI_TRAVEL,UI_DASH,UI_DIAG,UI_RING,UI_CITYSELECT,UI_AUDIO};
static const uint8_t menu_width[]={W_HOME,W_REAL,W_FORECAST,W_ROOM,W_FOCUS,W_ALARM,W_HISTORY,W_TRAVEL,W_DASH,W_DIAG,W_RING,64,64};
static unsigned weekday_now(void){
    static const uint8_t offset[]={0,3,2,5,0,3,5,1,4,6,2,4};
    unsigned y=2000+rtc_time[5],m=rtc_time[4],d=rtc_time[3];
    if(!rtc_ok||m<1||m>12)return 0;
    if(m<3)y--;
    return (y+y/4-y/100+y/400+offset[m-1]+d)%7;
}
static void time_alarm_tick(uint32_t now){
    uint16_t date;
    if(rtc_ok){
        date=calendar_stamp(rtc_time[5],rtc_time[4],rtc_time[3]);
        /* Records from v1.0 kept only the day; resolve once when date is known. */
        if((alarm_stamp&0xff00U)==0xff00U)
            alarm_stamp=((uint8_t)alarm_stamp==rtc_time[3])?date:0;
        if(date&&alarm_on&&rtc_time[2]==alarm_hour&&rtc_time[1]==alarm_minute&&alarm_stamp!=date){
            unsigned w=weekday_now();
            if(alarm_repeat==0||alarm_repeat==3||(alarm_repeat==1&&w>=1&&w<=5)||(alarm_repeat==2&&(w==0||w==6))){
                alarm_stamp=date;alarm_active=1;alarm_started=now;alarm_snoozes=0;snooze_armed=0;
                if(alarm_repeat==3)alarm_on=0;
            }
        }
    }
    if(snooze_armed&&(int32_t)(now-snooze_until)>=0){snooze_armed=0;alarm_active=1;alarm_started=now;}
    if(alarm_active&&(uint32_t)(now-alarm_started)>=60000U)alarm_active=0;
}

static void icon_draw(unsigned kind,unsigned size,int x,int y){
    unsigned i,j,k;const uint8_t *p;
    if(kind>18)kind=18;
    p=ui_icons+weather_icons[kind]*160+(size==16?128:0);
    for(i=0;i<size/8;i++)for(j=0;j<size;j++)for(k=0;k<8;k++)
        if(p[i*size+j]&(1U<<k))pixel(x+j,y+i*8+k,1);
}
static void weather_word(unsigned kind,unsigned x,unsigned row){
    if(kind>18)kind=18;
    zh(weather_labels[kind],weather_widths[kind],x,row);
}
static void ascii_right(const char*s,unsigned right,unsigned row){
    unsigned n=strlen(s)*8;if(n>right)return;ascii16(s,right-n,row);
}
static void source_logo(int x,int y){
    /* Same 5x7 raster attribution as ui_v2.source. */
    const char *s="SENIVERSE";unsigned j,k;const uint8_t *g;
    while(*s){
        g=letters[*s++-'A'];
        for(j=0;j<5;j++)for(k=0;k<7;k++)if(g[j]&(1U<<k))pixel(x+j,y+k,1);
        x+=6;
    }
}
static int number_draw(const char*s,int x,int y,int compact){
    static const uint8_t mask[]={0x3f,0x06,0x5b,0x4f,0x66,0x6d,0x7d,0x07,0x7f,0x6f};
    static const uint8_t a[7][4]={{3,0,12,3},{15,3,3,10},{15,16,3,10},{3,26,12,3},{0,16,3,10},{0,3,3,10},{3,13,12,3}};
    static const uint8_t b[7][4]={{3,0,7,2},{10,2,2,8},{10,12,2,8},{3,21,7,2},{0,12,2,8},{0,2,2,8},{3,10,7,2}};
    const uint8_t (*seg)[4]=compact?b:a;
    unsigned k,m;
    while(*s){
        char c=*s++;m=c>='0'&&c<='9'?mask[c-'0']:0x40;
        for(k=0;k<7;k++)if(m&(1U<<k))block(x+seg[k][0],y+seg[k][1],seg[k][2],seg[k][3]);
        x+=compact?14:21;
    }
    return x;
}
static void dial_point(int min,int r,int *x,int *y){
    static const int8_t d[12][2]={{0,-100},{50,-87},{87,-50},{100,0},{87,50},{50,87},{0,100},{-50,87},{-87,50},{-100,0},{-87,-50},{-50,-87}};
    int q=(min%60)/5,k=min%5,j=(q+1)%12;
    *x=31+(d[q][0]*(5-k)+d[j][0]*k)*r/500;
    *y=31+(d[q][1]*(5-k)+d[j][1]*k)*r/500;
}
static void analog_clock_draw(void){
    int i,x,y,a,b;char s[20];
    for(i=0;i<60;i+=5){
        dial_point(i,26,&x,&y);dial_point(i,i%15?25:23,&a,&b);segline(a,b,x,y);
    }
    if(rtc_ok){
        dial_point(rtc_time[2]*5+rtc_time[1]/12,15,&x,&y);segline(31,31,x,y);segline(32,31,x+1,y);
        dial_point(rtc_time[1],21,&x,&y);segline(31,31,x,y);disc_scene(31,31,2,1);
        sprintf(s,"%02u:%02u",rtc_time[2],rtc_time[1]);
    }else strcpy(s,"--:--");
    ascii16(s,66,0);
    if(rtc_ok){sprintf(s,"%02u/%02u",rtc_time[4],rtc_time[3]);ascii16(s,66,2);zh(week_label[weekday_now()],48,66,4);}
}
static void show(void){
    char s[32];uint8_t flags=(have_frame&&(uint32_t)(ms-last_rx)<60000)?frame[4]:0;
    unsigned i,j,k,kind=(flags&4)&&weather_fresh()?frame[20]:18,idx;int x,y,prev;
    if(!weather_fresh())flags&=(uint8_t)~12;
    memset(screen,0,sizeof(screen));
    if(page==7){
        render_scene();
        if(rtc_ok){sprintf(s,"%02u:%02u",rtc_time[2],rtc_time[1]);line(0,s);}
    }else if(page==0){
        if(clock_face==1){
            analog_clock_draw();
            if(flags&4)sprintf(s,"%dC",(int)(int8_t)frame[7]);else strcpy(s,"--C");
            ascii16(s,66,6);
        }else{
            if(rtc_ok){sprintf(s,"%02u/%02u",rtc_time[4],rtc_time[3]);ascii16(s,0,0);zh(week_label[weekday_now()],48,80,0);}
            else ascii16("--/--",0,0);
            if(clock_face==0)source_logo(42,4);
            if(rtc_ok)sprintf(s,"%02u:%02u",rtc_time[2],rtc_time[1]);else strcpy(s,"--:--");
            large_clock(s);
            if(clock_face!=2){
                if(clock_face==3&&rtc_ok&&(rtc_time[0]/10)%3==1&&(flags&1)){
                    zh(UI_INDOOR,32,0,6);sprintf(s,"%dC %u%%",(int)(int8_t)frame[5],frame[6]);ascii_right(s,128,6);
                }else if(clock_face==3&&rtc_ok&&(rtc_time[0]/10)%3==2&&(flags&8)){
                    zh(UI_DAY0,W_DAY0,0,6);sprintf(s,"%d~%dC",(int)(int8_t)frame[14],(int)(int8_t)frame[15]);ascii_right(s,128,6);
                }else{
                    zh(cities_label[city_idx],32,0,6);icon_draw(kind,16,36,48);
                    if(flags&4)sprintf(s,"%d",(int)(int8_t)frame[7]);else strcpy(s,"--");
                    ascii_right(s,112,6);zh(UI_DEG,W_DEG,112,6);
                }
            }
        }
    }else if(page==1){
        zh(cities_label[city_idx],32,0,0);source_logo(74,4);
        if(flags&4)sprintf(s,"%d",(int)(int8_t)frame[7]);else strcpy(s,"--");
        x=number_draw(s,1,17,0);zh(UI_DEG,W_DEG,x+1,2);
        icon_draw(kind,32,96,16);weather_word(kind,64,4);
        if(flags&4){zh(UI_UPDATE,W_UPDATE,0,6);if(weather_fresh())sprintf(s,"%02u:%02u",frame[27],frame[28]);else strcpy(s,"--:--");ascii16(s,40,6);}
        else {zh(UI_NODATA,W_NODATA,0,6);ascii_right((flags&16)?"WAIT":"OFFLINE",128,6);}
    }else if(page==2){
        if(flags&8){
            for(i=0;i<3;i++){
                k=weather_fresh()?frame[21+i]:18;icon_draw(k,16,0,i*16);
                if(weather_fresh())sprintf(s,"%02u",frame[24+i]);else strcpy(s,"--");ascii16(s,18,i*2);
                weather_word(k,36,i*2);
                sprintf(s,"%d~%d",(int)(int8_t)frame[14+2*i],(int)(int8_t)frame[15+2*i]);
                ascii_right(s,128,i*2);
            }
        }else {zh(UI_NODATA,W_NODATA,0,2);ascii16((flags&16)?"WAIT":"OFFLINE",0,4);}
        source_logo(0,52);zh(UI_DEG,W_DEG,112,6);
    }else if(page==3){
        zh(UI_INDOOR,W_INDOOR,0,0);zh(UI_HUM,W_HUM,96,0);block(64,16,1,31);
        if(flags&1)sprintf(s,"%d",(int)(int8_t)frame[5]);else strcpy(s,"--");
        x=number_draw(s,1,17,1);zh(UI_DEG,W_DEG,x+1,2);
        if(flags&1)sprintf(s,"%u",frame[6]);else strcpy(s,"--");
        x=number_draw(s,68,17,1);ascii16("%",x+1,2);
        if(flags&1){
            block(68,43,60,1);block(68,46,60,1);block(68,43,1,4);block(127,43,1,4);block(70,44,56*frame[6]/100,2);
            if(frame[6]<35)zh(UI_DRY,W_DRY,0,6);
            else if(frame[6]>70)zh(UI_HUMID,W_HUMID,0,6);
            else if((int8_t)frame[5]<18)zh(UI_COLD,W_COLD,0,6);
            else if((int8_t)frame[5]>28)zh(UI_HOT,W_HOT,0,6);
            else zh(UI_COMFORT,W_COMFORT,0,6);
        }else zh(UI_SENSORFAIL,W_SENSORFAIL,0,6);
        if(light_ok){sprintf(s,"%u lx",lux);ascii_right(s,128,6);}
    }else if(page==4){
        zh(UI_FOCUS,W_FOCUS,0,0);
        if(focus_done)zh(UI_DONE,W_DONE,96,0);
        else if(focus_run)zh(UI_TIMING,W_TIMING,96,0);
        else {sprintf(s,"%u/%lum",focus_count,(unsigned long)focus_total_minutes);ascii_right(s,128,0);}
        sprintf(s,"%02lu:%02lu",(unsigned long)(focus_seconds/60),(unsigned long)(focus_seconds%60));
        large_clock(s);
        block(2,24,5,1);block(8,24,5,1);block(2,25,1,8);block(12,25,1,8);block(7,25,1,9);block(2,33,5,1);block(8,33,5,1);
        ascii16("#",0,6);
        if(focus_done)zh(UI_RESET,W_RESET,16,6);
        else if(focus_run)zh(UI_STOP,W_STOP,16,6);
        else zh(UI_RUN,W_RUN,16,6);
        if(!focus_run)ascii16("2/8",72,6);
        else {block(68,54,58,1);block(68,58,58,1);block(68,55,1,3);block(125,55,1,3);
            block(70,56,(int)((focus_minutes*60U-focus_seconds)*54U/(focus_minutes*60U)),1);}
    }else if(page==5){
        zh(UI_ALARM,W_ALARM,0,0);zh(repeat_label[alarm_repeat],repeat_width[alarm_repeat],32,0);
        if(alarm_active)zh(UI_RINGING,W_RINGING,96,0);
        else if(snooze_armed)zh(UI_SNOOZE,W_SNOOZE,96,0);
        else if(alarm_on)zh(UI_ON,W_ON,96,0);else zh(UI_OFF,W_OFF,96,0);
        if(alarm_edit)edit_time_text(s,alarm_input,alarm_digits);
        else sprintf(s,"%02u:%02u",alarm_hour,alarm_minute);
        large_clock(s);
        ascii16("#",0,6);
        if(alarm_active)zh(UI_SNOOZE,W_SNOOZE,16,6);
        else zh(UI_SET,W_SET,16,6);
        if(alarm_edit){ascii16("C CLR",80,6);}
        else {ascii16("D",64,6);zh(UI_ON,W_ON,80,6);}
    }else if(page==6){
        zh(UI_TEMP,W_TEMP,0,0);zh(UI_HUM,W_HUM,96,0);block(63,16,1,32);
        for(j=0;j<2;j++){
            x=j?65:0;for(i=0;i<60;i+=4)pixel(x+i,47,1);
            prev=-1;
            for(i=0;i<hist_count;i++){
                idx=(hist_head+60-hist_count+i)%60;
                y=47-clamp_i(j?hist_hum[idx]:(hist_temp[idx]+10)*100/60,0,100)*30/100;
                k=x+60-hist_count+i;
                pixel(k,y,1);
                if(prev>=0)segline(k-1,prev,k,y);
                prev=y;
            }
            if(hist_count){idx=(hist_head+59)%60;sprintf(s,"%d%s",j?hist_hum[idx]:hist_temp[idx],j?"%":"C");}
            else strcpy(s,"--");
            ascii16(s,x,6);
        }
    }else if(page==8){
        ascii16("SkyDesk LAN",0,0);
        ascii16((flags&16)?"WIFI OK":"OFFLINE",0,2);
        if(ip_valid&&(flags&16)){sprintf(s,"%u.%u.%u.%u",ip_octets[0],ip_octets[1],ip_octets[2],ip_octets[3]);ascii16(s,0,4);}else ascii16("IP WAIT",0,4);
        ascii16("PORT 8080",0,6);
    }else if(page==12){
        static const uint8_t *const labels[]={AU_0,AU_1,AU_2,AU_3,AU_4,AU_5,AU_6,AU_7,AU_8,AU_9,AU_10};
        static const uint8_t widths[]={32,32,32,0,0,64,64,64,64,64,64};
        unsigned val[]={audio_mode,audio_track+1,audio_volume,audio_news,audio_forecast,audio_order,audio_quiet,audio_focus_music,audio_alarm_tone,audio_focus_tone,audio_alert_volume};
        zh(UI_AUDIO,64,0,0);
        ascii_right((muted||soft_mute)?"MUTE":"4/6#",128,0);
        for(i=0;i<3;i++){
            k=(audio_menu_sel+i)%11;
            if(i==0)ascii16(">",0,2+i*2);
            if(k==3)ascii16("19:00",8,2+i*2);else if(k==4)ascii16("19:30",8,2+i*2);else zh(labels[k],widths[k],8,2+i*2);
            if(k==0)strcpy(s,val[k]==0?"OFF":val[k]==1?"AUTO":"ON");
            else if(k==3||k==4||k==6||k==7)strcpy(s,val[k]?"ON":"OFF");
            else if(k==5)strcpy(s,val[k]==0?"LOOP":val[k]==1?"SEQ":"RAND");
            else if(k==2||k==10)sprintf(s,"%u%%",val[k]);
            else sprintf(s,"%u",val[k]);
            ascii_right(s,128,2+i*2);
        }
    }else if(page==11){
        zh(UI_CITYSELECT,64,0,0);ascii_right("2/8 #OK",128,0);
        for(i=0;i<3;i++){k=(city_choice+i)%7;if(i==0)ascii16(">",0,2);zh(cities_label[k],32,16,2+i*2);if(k==city_idx)ascii16("*",64,2+i*2);}
    }else if(page==10){
        zh(UI_MENU,W_MENU,0,0);ascii_right("2/8 #OK",128,0);
        for(i=0;i<3;i++){
            k=(menu_sel+i)%13;
            if(i==0)ascii16(">",0,2);
            zh(menu_label[k],menu_width[k],16,2+i*2);
            if(k==10)ascii_right(ring_enabled?"ON":"OFF",128,2+i*2);
        }
    }else{
        line(0,"SKYDESK FINAL RC1");
        sprintf(s,"PCF %s KEY %s",pcf_ok?"OK":"--",keys_ok?"OK":"--");line(1,s);
        sprintf(s,"MPU %s RTC %s",mpu_ok?"OK":"--",rtc_ok?"OK":"--");line(2,s);
        sprintf(s,"TILT %d AXIS %c",(int)tilt,pose_axis?'Y':'X');line(3,s);
        sprintf(s,"ERR %lu OVR %lu",(unsigned long)(rx_bad%1000),(unsigned long)(rx_overrun%1000));line(4,s);
        sprintf(s,"MUTE %u RX %lu",muted,(unsigned long)(rx_ok%100000));line(5,s);
        line(6,"A AXIS C ZERO D DIR");
        sprintf(s,"KEY %c  1 HOME",key_shown);line(7,s);
    }
    if(alarm_active){block(0,0,128,2);block(0,62,128,2);}
    if(!oled_ok){oled_shadow_valid=0;oled_ok=oled_init();}
    if(oled_ok)oled_ok=oled_flush();
}

int main(void){
    uint32_t last_show=0,last_scan=0,last_sensor=0,last_pose=0,last_ring=0,last_telemetry=0;
    uint8_t v=0x10;char k=0,prev=0,stable=0;
    unsigned stable_count=0,j;
    init_hw();settings_load();telemetry_tick();delay_ms(100);scan_bus(&i1,scan1);scan_bus(&i2,scan2);oled_ok=oled_init();
    iw(&i1,0x23,&v,1);regwrite(&i1,0x68,0x6b,0);
    show();
    while(1){
        if(network_ready){
            __disable_irq();for(j=0;j<4;j++)ip_octets[j]=network_mb[5+j];ip_valid=network_mb[4]&1;network_ready=0;__enable_irq();
        }
        if(mb_ready){
            __disable_irq();for(j=0;j<32;j++)frame[j]=mb[j];mb_ready=0;__enable_irq();
            have_frame=1;last_rx=ms;
            if((frame[4]&2)&&(!rtc_synced||(uint32_t)(ms-last_rtc)>3600000)){
                if(set_rtc()){rtc_synced=1;last_rtc=ms;}
            }
        }
        if((uint32_t)(ms-last_scan)>=40){
            last_scan=ms;read_inputs();k=scan_keys();
            if(k==prev){if(stable_count<2)stable_count++;}
            else{prev=k;stable_count=0;}
            if(stable_count>=1&&k!=stable){
                stable=k;
                if(k){
                    key_shown=k;
                    if(alarm_active){
                        alarm_active=0;snooze_armed=0;
                        if(k=='#'&&alarm_snoozes<3){snooze_until=ms+300000U;snooze_armed=1;alarm_snoozes++;}
                        k=0; /* Consume dismissal key. */
                    }
                    else if(k=='*'){page=0;alarm_edit=0;}
                    else if(page==11&&k=='2'){city_choice=(city_choice+6)%7;}
                    else if(page==11&&k=='8'){city_choice=(city_choice+1)%7;}
                    else if(page==11&&k=='#'){city_idx=city_choice;page=1;}
                    else if(page==12&&k=='2'){audio_menu_sel=(audio_menu_sel+10)%11;}
                    else if(page==12&&k=='8'){audio_menu_sel=(audio_menu_sel+1)%11;}
                    else if(page==12&&(k=='4'||k=='6'||k=='#')){
                        int d=k=='4'?-1:1;
                        switch(audio_menu_sel){
                            case 0:audio_mode=(audio_mode+3+d)%3;break;
                            case 1:audio_track=(audio_track+6+d)%6;break;
                            case 2:audio_volume=(audio_volume+125+25*d)%125;break;
                            case 3:audio_news^=1;break;
                            case 4:audio_forecast^=1;break;
                            case 5:audio_order=(audio_order+4+d)%4;break;
                            case 6:audio_quiet^=1;break;
                            case 7:audio_focus_music^=1;break;
                            case 8:audio_alarm_tone=(audio_alarm_tone+8+d)%8;break;
                            case 9:audio_focus_tone=(audio_focus_tone+8+d)%8;break;
                            case 10:audio_alert_volume=25+(audio_alert_volume-25+100+25*d)%100;break;
                        }
                    }else if(page==12&&k=='A'){audio_request_kind=1;audio_request++;}
                    else if(page==12&&k=='D'){audio_request_kind=2;audio_request++;}
                    else if(page==12&&k=='C'){soft_mute^=1;}
                    else if(page!=9&&page!=5&&k=='C'){soft_mute^=1;}
                    else if(page==7&&k=='1'){role=(role+1)%4;variant=0;mode=0;depth=0;phase=0;action_active=0;scene_pause=0;visit_last=65535;}
                    else if(page==7&&k=='3'){variant^=1;visit_last=65535;}
                    else if(page==7&&k=='2'){if(speed<3)speed++;}
                    else if(page==7&&k=='8'){if(speed>1)speed--;}
                    else if(page==7&&k=='4'){direction=-1;visit_last=65535;}
                    else if(page==7&&k=='6'){direction=1;visit_last=65535;}
                    else if(page==7&&k=='D'){if(role!=3)mode^=1;}
                    else if(page==7&&k=='5'){if(role==1)depth=(depth+1)%3;action_active=1;action_start=ms;scene_pause=0;}
                    else if(page==7&&k=='7'){collect_scene();}
                    else if(page==7&&k=='#')scene_pause=!scene_pause;
                    else if(page==9&&k=='A'){pose_axis^=1;pose_filtered=0;tilt_zero=0;}
                    else if(page==9&&k=='C'){tilt_zero=pose_filtered/16;}
                    else if(page==9&&k=='D'){pose_sign^=1;}
                    else if(page==0&&k=='A'){audio_menu_sel=0;page=12;}
                    else if(page==0&&k=='#')clock_face=(clock_face+1)%4;
                    else if(page==4&&k=='#'){toggle_focus(ms);}
                    else if(page==4&&!focus_run&&(k=='2'||k=='8')){
                        if(k=='2'&&focus_minutes<60)focus_minutes++;
                        if(k=='8'&&focus_minutes>1)focus_minutes--;
                        focus_seconds=focus_minutes*60;focus_remainder_ms=0;focus_done=0;
                    }else if(page==5&&k=='#'){
                        if(!alarm_edit){alarm_edit=1;alarm_input=0;alarm_digits=0;}
                        else if(alarm_digits==4&&alarm_input/100<24&&alarm_input%100<60){alarm_hour=alarm_input/100;alarm_minute=alarm_input%100;alarm_edit=0;alarm_stamp=0;snooze_armed=0;}
                    }else if(page==5&&alarm_edit&&k>='0'&&k<='9'){
                        if(alarm_digits<4){alarm_input=alarm_input*10+k-'0';alarm_digits++;}
                    }else if(page==5&&alarm_edit&&k=='C'){alarm_input=0;alarm_digits=0;}
                    else if(page==5&&k=='D'){alarm_on=!alarm_on;alarm_active=0;alarm_stamp=0;snooze_armed=0;}
                    else if(page==5&&k=='C'){alarm_repeat=(alarm_repeat+1)%4;}
                    else if(page==10&&k=='2'){menu_sel=(menu_sel+12)%13;}
                    else if(page==10&&k=='8'){menu_sel=(menu_sel+1)%13;}
                    else if(page==10&&k=='#'){if(menu_sel<10)page=menu_sel;else if(menu_sel==10)ring_enabled^=1;else if(menu_sel==11){city_choice=city_idx;page=11;}else{audio_menu_sel=0;page=12;}}
                    else if(k=='0'){page=10;menu_sel=0;}
                    else if(k>='1'&&k<='9')page=(uint8_t)(k-'1');
                    if(k=='B'){ring_enabled^=1;}
                }
            }
        }
        if((uint32_t)(ms-last_sensor)>=1000){last_sensor=ms;read_sensors();}
        if((uint32_t)(ms-last_pose)>=50){last_pose=ms;pose_sample();}
        if(page==7)scene_tick();
        if(focus_run&&(uint32_t)(ms-focus_tick)>=1000U-focus_remainder_ms)advance_focus(ms);
        time_alarm_tick(ms);
        if((uint32_t)(ms-hist_tick)>=60000&&have_frame&&(frame[4]&1)&&(uint32_t)(ms-last_rx)<60000){
            hist_tick=ms;hist_temp[hist_head]=(int8_t)frame[5];hist_hum[hist_head]=frame[6];
            hist_head=(hist_head+1)%60;if(hist_count<60)hist_count++;
        }
        audio_mute=muted||soft_mute;
        audio_music_gain=audio_volume;audio_voice_gain=audio_alert_volume;
        ring_poll();
        settings_tick();
        if((uint32_t)(ms-last_telemetry)>=100){last_telemetry=ms;telemetry_tick();}
        if((uint32_t)(ms-last_ring)>=200){last_ring=ms;ring_tick();}
        if((uint32_t)(ms-last_show)>=(page==7?100:500)){last_show=ms;show();}
    }
}
